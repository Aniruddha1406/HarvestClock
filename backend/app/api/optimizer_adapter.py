"""API adapter for the independent CP-SAT optimizer and decision simulator."""
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException

from ..models import v1 as dto
from ..optimizer.profit import Tariff
from ..optimizer.scheduler import solve
from ..optimizer.simulator import SimulationAssumptions, simulate
from .allocations import build_allocations


class OptimizerService:
    def _tariff(self, request: dto.SimulateRequest, baseline: Tariff) -> Tariff:
        values = {}
        if request.transportation_cost_paise_per_kg is not None:
            values["transport_paise_per_kg"] = request.transportation_cost_paise_per_kg
        if request.weather_loss_pct is not None:
            values["weather_yield_loss_pct"] = {
                **baseline.weather_yield_loss_pct,
                (request.crop_id, request.as_of): request.weather_loss_pct,
            }
        return baseline.model_copy(update=values)

    def simulate(
        self, request: dto.SimulateRequest, farm: dto.Farm, markets: dto.Markets, *, tariff: Tariff | None = None,
    ) -> dto.Simulation:
        crop = next((item for item in farm.crops if item.id == request.crop_id), None)
        if crop is None:
            raise HTTPException(422, f"Cannot simulate: unknown crop_id '{request.crop_id}' for farm '{farm.id}'.")
        market = next((item for item in markets.markets if item.id == request.market_id), None)
        if market is None:
            raise HTTPException(422, f"Cannot simulate: unknown market_id '{request.market_id}' for farm '{farm.id}'.")

        projected_days: list[str] = []
        farmer_price_days: set = set()
        all_crop_quotes = [q for q in market.quotes if q.crop_id == crop.id]
        missing_date_objs = [
            day for day in (request.as_of, request.compare_day)
            if not any(q.day == day for q in all_crop_quotes)
        ]

        if request.expected_price_paise_per_kg is not None:
            markets = markets.model_copy(deep=True)
            market = next(m for m in markets.markets if m.id == request.market_id)
            all_crop_quotes = [q for q in market.quotes if q.crop_id == crop.id]
            target_days = missing_date_objs if missing_date_objs else [request.as_of, request.compare_day]
            price_inr = request.expected_price_paise_per_kg / 100
            for day in target_days:
                farmer_price_days.add(day)
                if any(q.day == day for q in all_crop_quotes):
                    projected_days.append(
                        f"{day}: farmer-provided price estimate (₹{price_inr:,.2f}/kg) used instead of market quote."
                    )
                    continue
                history = [q for q in all_crop_quotes if q.day <= day]
                candidates = history or all_crop_quotes
                if candidates:
                    reference = (
                        max(candidates, key=lambda q: q.day)
                        if history
                        else min(candidates, key=lambda q: abs((q.day - day).days))
                    )
                    market.quotes.append(
                        reference.model_copy(
                            update={
                                "day": day,
                                "price_paise_per_kg": request.expected_price_paise_per_kg,
                            }
                        )
                    )
                    projected_days.append(
                        f"{day}: farmer-provided price estimate (₹{price_inr:,.2f}/kg) with demand carried from {reference.day} (not live market data)."
                    )
                else:
                    assumed_demand = max(crop.quantity_kg, farm.resources.truck_kg_per_day, 1000)
                    market.quotes.append(
                        dto.Quote(
                            crop_id=crop.id,
                            day=day,
                            price_paise_per_kg=request.expected_price_paise_per_kg,
                            demand_kg=assumed_demand,
                        )
                    )
                    projected_days.append(
                        f"{day}: farmer-provided price estimate (₹{price_inr:,.2f}/kg) used because no mandi quote was available; "
                        f"assumed demand of {assumed_demand} kg is a planning estimate, not live market data."
                    )

        missing_days = [
            day.isoformat()
            for day in (request.as_of, request.compare_day)
            if not any(
                quote.crop_id == request.crop_id and quote.day == day
                for quote in market.quotes
            )
        ]
        if len(missing_days) == 2:
            raise HTTPException(
                422,
                f"No mandi price is available for {crop.name} at {market.name} on {', '.join(missing_days)}. "
                "Please enter an Expected mandi price (₹/kg) above to run the simulation.",
            )

        tariff = self._tariff(request, tariff or Tariff())
        assumptions = SimulationAssumptions(
            prices_by_day={
                day: request.expected_price_paise_per_kg
                for day in farmer_price_days
            }
            if request.expected_price_paise_per_kg is not None else {},
            workers=request.labour_availability,
            storage_paise_per_kg_night=request.storage_cost_paise_per_kg_night,
        )
        comparison = simulate(farm, markets, request, tariff=tariff, assumptions=assumptions)
        try:
            result = comparison.to_v1()
            result.explanation.assumptions.extend(projected_days)
            return result
        except TimeoutError as exc:
            raise HTTPException(503, str(exc)) from exc

    def optimize(self, request: dto.OptimizeRequest, farm: dto.Farm, markets: dto.Markets) -> dto.OptimizationResult:
        result = solve(farm, markets, request)
        if result.amounts_paise is None:
            raise ValueError("; ".join(result.conflicts) or "Optimization is infeasible")
        allocations = []
        for row in result.schedule:
            for market_id, loads in row.sales_kg.items():
                for crop_id, quantity in loads.items():
                    if quantity:
                        allocations.append(dto.Allocation(
                            crop_id=crop_id, market_id=market_id, harvest_day=row.day,
                            sale_day=row.day, quantity_kg=quantity,
                            workers=max(1, row.workers[crop_id]),
                            revenue_paise=0, cost_paise=0, net_paise=0,
                        ))
        totals = dto.Returns(revenue_paise=result.amounts_paise["revenue"],
                             cost_paise=result.amounts_paise["cost"],
                             net_paise=result.amounts_paise["net"])
        plan = dto.HarvestPlan(id=f"plan-{uuid4().hex[:12]}", farm_id=farm.id, status="draft",
                               allocations=allocations, totals=totals, source=farm.source)
        return dto.OptimizationResult(
            plan=plan,
            explanation=dto.AIExplanation(generator="rules", summary="CP-SAT schedule generated.",
                                          reasons=[f"Solver status: {result.status}."], assumptions=[]),
            warnings=result.conflicts,
        )

    def replan(self, request: dto.ReplanRequest, farm: dto.Farm, markets: dto.Markets, current: dto.HarvestPlan) -> dto.OptimizationResult:
        from ..optimizer.crisis import Actuals, Disruption, replan
        from ..optimizer.scheduler import SolverResult
        event = request.event
        kinds = {"worker_shortage": "labour_shortage", "storage_loss": "storage_failure", "truck_loss": "vehicle_failure"}
        markets, projected = self.planning_market_scenario(farm, markets, request)
        if not any(q.demand_kg > 0 and request.as_of <= q.day <= request.through
                   for market in markets.markets for q in market.quotes):
            raise HTTPException(422, "No market demand is available on these planning dates. Load market data or choose dates covered by your harvest plan.")
        comparison = replan(current, farm, markets, request, Actuals(), Disruption(
            kind=kinds.get(event.kind, event.kind), severity_pct=event.unavailable_pct, day=event.day,
            affected_crops=event.affected_crop_ids), allow_draft=True, time_limit_seconds=20)
        outcome = comparison.revised
        if outcome.net_paise is None:
            if outcome.status == "unknown":
                raise ValueError("Crisis replanning timed out before finding a schedule. Try a shorter planning horizon.")
            raise ValueError(f"Crisis replanning returned {outcome.status}")
        prices = {(m.id,q.crop_id,q.day): q.price_paise_per_kg for m in markets.markets for q in m.quotes}
        revenue = sum(prices[mid,cid,row.day] * kg for row in outcome.future
                      for mid,load in row.sales_kg.items() for cid,kg in load.items())
        totals = dto.Returns(revenue_paise=revenue, cost_paise=revenue-outcome.net_paise, net_paise=outcome.net_paise)
        result = SolverResult(outcome.status, 0, outcome.future,
                              {"revenue":revenue, "cost":totals.cost_paise,"net":totals.net_paise}, None)
        plan = dto.HarvestPlan(id=f"plan-{uuid4().hex[:12]}", farm_id=farm.id, status="draft",
                    allocations=build_allocations(result, markets), totals=totals, source=farm.source)
        return dto.OptimizationResult(plan=plan, baseline_net_paise=comparison.baseline.net_paise,
            loss_avoided_paise=comparison.loss_avoided_paise, warnings=comparison.remaining_risks + (
                ["Future dates without quotes use the latest known price and daily demand as assumptions in both schedules."]
                if projected else []
            ),
            explanation=dto.AIExplanation(generator="rules", summary=f"Replanned for {event.kind}.",
            reasons=[f"Solver status: {outcome.status}."], assumptions=["Start-of-horizon scenario with no opening inventory."]))


    @staticmethod
    def planning_market_scenario(farm: dto.Farm, markets: dto.Markets, request: dto.OptimizeRequest):
        """Use the same dated inputs and explicit forward assumptions in both solves."""
        markets = markets.model_copy(deep=True)
        crop_ids = {crop.id for crop in farm.crops}
        projected = False
        for market in markets.markets:
            market.quotes = [q for q in market.quotes if q.crop_id in crop_ids]
            if market.source != "live":
                continue
            latest = {}
            occupied = {(q.crop_id, q.day) for q in market.quotes}
            for quote in sorted(market.quotes, key=lambda q: q.day):
                if quote.day <= request.as_of:
                    latest[quote.crop_id] = quote
            for offset in range((request.through - request.as_of).days + 1):
                day = request.as_of + timedelta(days=offset)
                for crop_id, quote in latest.items():
                    if (crop_id, day) not in occupied:
                        market.quotes.append(quote.model_copy(update={"day": day}))
                        projected = True
        markets.markets = [m for m in markets.markets if m.quotes]
        return markets, projected
