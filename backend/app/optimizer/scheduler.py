"""Optimize a frozen farm and market snapshot on an inclusive daily horizon."""
from dataclasses import dataclass, field
from datetime import date
from math import isfinite

from ortools.sat.python import cp_model
from ..models.v1 import Farm, Markets, OptimizeRequest
from .constraints import build
from .profit import Tariff, cash_cost, net_return
from .validation import validate_result


@dataclass
class Day:
    day: date
    harvested_kg: dict[str, int]
    workers: dict[str, int]
    stored_kg: dict[str, int]
    sales_kg: dict[str, dict[str, int]]  # market -> crop -> kg
    trips: dict[str, int]
    # Nonempty batch movements: (crop, harvest date) -> (sold, closing stock).
    batches: dict[tuple[str, date], tuple[int, int]] = field(default_factory=dict)
    weather_loss_kg: dict[str, int] = field(default_factory=dict)
    spoilage_kg: dict[str, int] = field(default_factory=dict)

    @property
    def storage_used_kg(self):
        return sum(self.stored_kg.values())

    @property
    def transport_used_kg(self):
        return sum(sum(load.values()) for load in self.sales_kg.values())


@dataclass
class SolverResult:
    status: str
    runtime_seconds: float
    schedule: list[Day]
    amounts_paise: dict[str, int] | None
    unharvested_kg: dict[str, int] | None
    unsold_kg: dict[str, int] | None = None
    objective_bound_paise: float | None = None
    conflicts: list[str] = field(default_factory=list)
    operating_costs_paise: dict[str, int] | None = None


def solve(farm: Farm, markets: Markets, request: OptimizeRequest, *,
          tariff: Tariff | None = None, require_full_harvest: bool = False,
          time_limit_seconds: float = 10.0, random_seed: int = 0,
          required_harvest: tuple[str, date] | None = None,
          daily_resource_limits: dict[date, dict[str, int]] | None = None,
          harvest_limits: dict[tuple[str, date], int] | None = None) -> SolverResult:
    if not isfinite(time_limit_seconds) or time_limit_seconds < 0:
        raise ValueError("Time limit must be finite and nonnegative")
    tariff = tariff or Tariff()
    model, v, daily = build(
        farm,
        markets,
        request,
        tariff,
        require_full_harvest,
        daily_resource_limits=daily_resource_limits,
        harvest_limits=harvest_limits,
    )
    if required_harvest is not None:
        cid, day = required_harvest
        if required_harvest not in v.harvest:
            raise ValueError("Required harvest must refer to a farm crop and planning day")
        lot = next(c for c in farm.crops if c.id == cid)
        model.add(v.harvest[cid, day] == lot.quantity_kg)
    error = model.validate()
    if error:
        raise ValueError(f"Invalid CP-SAT model: {error}")
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = random_seed
    status = solver.solve(model)
    result = SolverResult(solver.status_name(status).lower(), solver.wall_time, [], None, None)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if status == cp_model.UNKNOWN:
            # CP-SAT can time out before computing a relaxation. Gross sales
            # at each lot's highest quote still give a valid optimistic bound.
            prices = {}
            for market in markets.markets:
                for quote in market.quotes:
                    if request.as_of <= quote.day <= request.through:
                        prices[quote.crop_id] = max(prices.get(quote.crop_id, 0), quote.price_paise_per_kg)
            result.objective_bound_paise = sum(c.quantity_kg * prices.get(c.id, 0) for c in farm.crops)
        if status == cp_model.INFEASIBLE and required_harvest:
            result.conflicts.append(f"Cannot harvest the full lot {cid} on {day} within resource, sales and budget limits.")
        elif status == cp_model.INFEASIBLE:
            core = solver.sufficient_assumptions_for_infeasibility()
            lots = ", ".join(v.requirements[i] for i in core)
            result.conflicts.append(f"Full harvest of [{lots}] conflicts with the supplied windows, resources or sales constraints.")
            window_workers = 0
            for crop in farm.crops:
                available_days = max(0, (min(crop.window_end, request.through)
                                         - max(crop.window_start, request.as_of)).days + 1)
                needed = (crop.quantity_kg + crop.kg_per_worker_day - 1) // crop.kg_per_worker_day
                window_workers += needed
                if needed > available_days * farm.resources.workers:
                    result.conflicts.append(f"{crop.id} needs at least {needed} worker-days; its window provides "
                                            f"{available_days * farm.resources.workers}.")
            if window_workers > len(daily) * farm.resources.workers:
                result.conflicts.append("Total required worker-days exceed the shared workforce over the horizon.")
            if sum(c.quantity_kg for c in farm.crops) * tariff.harvest_paise_per_kg > farm.resources.operating_budget_paise:
                result.conflicts.append("Harvest charges alone exceed the operating budget.")
        return result
    result.objective_bound_paise = solver.best_objective_bound
    totals = {name: 0 for name in next(iter(daily.values()))}
    remaining = {crop.id: crop.quantity_kg for crop in farm.crops}
    for day, terms in daily.items():
        def quantities(variables):
            return {cid: solver.value(variables[cid, day]) for cid in remaining}
        picked = quantities(v.harvest)
        sales = {m.id: {} for m in markets.markets}
        for (cid, mid, sale_day), variable in v.sold.items():
            if sale_day == day and (kg := solver.value(variable)):
                sales[mid][cid] = kg
        result.schedule.append(Day(day, picked, quantities(v.workers), quantities(v.stored),
                                   sales, {m.id: solver.value(v.trips[m.id, day]) for m in markets.markets}))
        row = result.schedule[-1]
        for (cid, birth, movement_day), (sold, closing) in v.batches.items():
            if movement_day == day:
                values = solver.value(sold), solver.value(closing)
                if any(values):
                    row.batches[cid, birth] = values
        for cid, kg in picked.items():
            usable = kg * (100 - tariff.weather_yield_loss_pct.get((cid, day), 0)) // 100
            row.weather_loss_kg[cid] = kg - usable
            opening = result.schedule[-2].stored_kg[cid] if len(result.schedule) > 1 else 0
            row.spoilage_kg[cid] = opening + usable - row.stored_kg[cid] - sum(
                load.get(cid, 0) for load in sales.values())
        for cid, kg in picked.items():
            remaining[cid] -= kg
        for name, expr in terms.items():
            totals[name] += solver.value(expr)
    totals["cost"] = cash_cost(totals) + totals["weather"]
    totals["net"] = net_return(totals)
    result.amounts_paise = totals
    result.unharvested_kg = remaining
    result.unsold_kg = {cid: sum(row.weather_loss_kg[cid] + row.spoilage_kg[cid]
                                 for row in result.schedule) for cid in remaining}
    result.operating_costs_paise = {
        "harvest": totals["harvest"], "storage": totals["storage"],
        "variable_transport": sum(row.transport_used_kg for row in result.schedule) * tariff.transport_paise_per_kg,
        "fixed_dispatch": sum(sum(row.trips.values()) for row in result.schedule) * tariff.dispatch_paise_per_trip,
    }
    validate_result(result, farm, markets, request, tariff, require_full_harvest)
    if required_harvest is not None:
        cid, day = required_harvest
        if result.schedule[(day - request.as_of).days].harvested_kg[cid] != lot.quantity_kg:
            raise ValueError("Returned allocation violates the required harvest")
    return result
