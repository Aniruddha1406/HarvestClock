"""API adapter for the independent CP-SAT optimizer and decision simulator."""
from datetime import date
from uuid import uuid4

from fastapi import HTTPException

from ..models import v1 as dto
from ..optimizer.profit import Tariff
from ..optimizer.scheduler import solve
from ..optimizer.simulator import SimulationAssumptions, simulate


class OptimizerService:
    def _tariff(self, request: dto.SimulateRequest) -> Tariff:
        values = {}
        if request.transportation_cost_paise_per_kg is not None:
            values["transport_paise_per_kg"] = request.transportation_cost_paise_per_kg
        if request.storage_cost_paise_per_kg_night is not None:
            values["storage_paise_per_kg_night"] = request.storage_cost_paise_per_kg_night
        if request.weather_loss_pct is not None:
            values["weather_yield_loss_pct"] = {(request.crop_id, request.as_of): request.weather_loss_pct}
        return Tariff(**{key: value for key, value in values.items() if key != "storage_paise_per_kg_night"})

    def simulate(self, request: dto.SimulateRequest, farm: dto.Farm, markets: dto.Markets) -> dto.Simulation:
        crop = next((item for item in farm.crops if item.id == request.crop_id), None)
        if crop is None:
            raise HTTPException(422, f"Cannot simulate: unknown crop_id '{request.crop_id}' for farm '{farm.id}'.")
        market = next((item for item in markets.markets if item.id == request.market_id), None)
        if market is None:
            raise HTTPException(422, f"Cannot simulate: unknown market_id '{request.market_id}' for farm '{farm.id}'.")

        missing_days = [
            day.isoformat()
            for day in (request.as_of, request.compare_day)
            if not any(
                quote.crop_id == request.crop_id and quote.day == day
                for quote in market.quotes
            )
        ]
        if missing_days:
            raise HTTPException(
                422,
                f"Cannot simulate: missing market quotes for crop '{request.crop_id}' "
                f"in market '{request.market_id}' on {', '.join(missing_days)}.",
            )

        tariff = self._tariff(request)
        assumptions = SimulationAssumptions(
            prices_by_day={day: request.expected_price_paise_per_kg for day in {request.as_of, request.compare_day}}
            if request.expected_price_paise_per_kg is not None else {},
            workers=request.labour_availability,
            storage_paise_per_kg_night=request.storage_cost_paise_per_kg_night,
        )
        comparison = simulate(farm, markets, request, tariff=tariff, assumptions=assumptions)
        return comparison.to_v1()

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
        del current
        event = request.event
        pct = event.unavailable_pct

        daily_resource_limits: dict[date, dict[str, int]] = {}
        harvest_limits: dict[tuple[str, date], int] = {}
        if event.kind == "worker_shortage":
            daily_resource_limits[event.day] = {
                "workers": farm.resources.workers * (100 - pct) // 100
            }
        elif event.kind == "truck_loss":
            daily_resource_limits[event.day] = {
                "truck_kg_per_day": farm.resources.truck_kg_per_day * (100 - pct) // 100
            }
        elif event.kind == "storage_loss":
            daily_resource_limits[event.day] = {
                "storage_capacity_kg": farm.resources.storage.capacity_kg * (100 - pct) // 100
            }

        if event.kind in {"frost", "heavy_rain"}:
            crop_ids = set(event.affected_crop_ids) or {crop.id for crop in farm.crops}
            unknown_crop_ids = crop_ids - {crop.id for crop in farm.crops}
            if unknown_crop_ids:
                raise HTTPException(422, f"Crisis event references unknown crops: {', '.join(sorted(unknown_crop_ids))}.")
            harvest_limits.update({
                (crop_id, event.day): next(crop.quantity_kg for crop in farm.crops if crop.id == crop_id)
                * (100 - pct) // 100
                for crop_id in crop_ids
            })

        result = solve(
            farm,
            markets,
            request,
            daily_resource_limits=daily_resource_limits,
            harvest_limits=harvest_limits,
        )
        if result.amounts_paise is None:
            raise ValueError("; ".join(result.conflicts) or "Replanning is infeasible")

        allocations = []
        for row in result.schedule:
            for market_id, loads in row.sales_kg.items():
                for crop_id, quantity in loads.items():
                    if quantity:
                        allocations.append(dto.Allocation(
                            crop_id=crop_id,
                            market_id=market_id,
                            harvest_day=row.day,
                            sale_day=row.day,
                            quantity_kg=quantity,
                            workers=max(1, row.workers[crop_id]),
                            revenue_paise=0,
                            cost_paise=0,
                            net_paise=0,
                        ))
        totals = dto.Returns(
            revenue_paise=result.amounts_paise["revenue"],
            cost_paise=result.amounts_paise["cost"],
            net_paise=result.amounts_paise["net"],
        )
        plan = dto.HarvestPlan(
            id=f"plan-{uuid4().hex[:12]}",
            farm_id=farm.id,
            status="draft",
            allocations=allocations,
            totals=totals,
            source=farm.source,
        )
        return dto.OptimizationResult(
            plan=plan,
            explanation=dto.AIExplanation(
                generator="rules",
                summary=f"Replanned after {event.kind} on {event.day.isoformat()}.",
                reasons=[f"Crisis unavailable capacity: {pct}%."],
                assumptions=[],
            ),
            warnings=result.conflicts,
        )
