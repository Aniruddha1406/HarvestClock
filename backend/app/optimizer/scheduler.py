"""Optimize a frozen farm and market snapshot on an inclusive daily horizon."""
from dataclasses import dataclass
from datetime import date
from math import isfinite

from ortools.sat.python import cp_model
from ..models.v1 import Farm, Markets, OptimizeRequest
from .constraints import build
from .profit import Tariff, cash_cost, net_return


@dataclass
class Day:
    day: date
    harvested_kg: dict[str, int]
    workers: dict[str, int]
    stored_kg: dict[str, int]
    sales_kg: dict[str, dict[str, int]]  # market -> crop -> kg
    trips: dict[str, int]


@dataclass
class SolverResult:
    status: str
    runtime_seconds: float
    schedule: list[Day]
    amounts_paise: dict[str, int] | None
    unharvested_kg: dict[str, int] | None


def solve(farm: Farm, markets: Markets, request: OptimizeRequest, *,
          tariff: Tariff | None = None, require_full_harvest: bool = False,
          time_limit_seconds: float = 10.0) -> SolverResult:
    if not isfinite(time_limit_seconds) or time_limit_seconds < 0:
        raise ValueError("Time limit must be finite and nonnegative")
    model, v, daily = build(farm, markets, request, tariff or Tariff(), require_full_harvest)
    error = model.validate()
    if error:
        raise ValueError(f"Invalid CP-SAT model: {error}")
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 1
    status = solver.solve(model)
    result = SolverResult(solver.status_name(status).lower(), solver.wall_time, [], None, None)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return result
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
        for cid, kg in picked.items():
            remaining[cid] -= kg
        for name, expr in terms.items():
            totals[name] += solver.value(expr)
    totals["cost"] = cash_cost(totals) + totals["weather"]
    totals["net"] = net_return(totals)
    result.amounts_paise = totals
    result.unharvested_kg = remaining
    return result
