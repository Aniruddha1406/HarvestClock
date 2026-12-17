"""API adapter for the independent CP-SAT optimizer and decision simulator."""
from datetime import date
from uuid import uuid4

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
        return self.optimize(request, farm, markets)
