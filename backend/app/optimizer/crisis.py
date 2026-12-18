"""In-memory, start-of-day crisis comparison. All percentages are scenario assumptions."""
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from ortools.sat.python import cp_model
from pydantic import Field
from typing import Annotated

from ..models.v1 import Allocation, Amount, DTO, Farm, HarvestPlan, Markets, OptimizeRequest
from .constraints import build
from .profit import Tariff, net_return
from .scheduler import Day

Percent = Annotated[int, Field(strict=True, ge=0, le=100)]
Kind = Literal["frost", "cold_wave", "dense_fog", "reduced_daylight", "labour_shortage",
               "vehicle_failure", "storage_failure", "market_price_decline", "heavy_rain"]
PRIMARY = {"heavy_rain": "yield", "frost": "yield", "cold_wave": "yield", "dense_fog": "truck", "reduced_daylight": "workers",
           "labour_shortage": "workers", "vehicle_failure": "truck", "storage_failure": "storage",
           "market_price_decline": "price"}


class Disruption(DTO):
    kind: Kind
    day: date
    severity_pct: Percent
    # Percentage reduction at full severity. Supplied profiles replace the default.
    reductions: dict[Literal["yield", "truck", "workers", "storage", "price", "demand"], Percent] | None = None
    extra_cost_paise_per_harvested_kg: Amount = 0
    affected_crops: list[str] = Field(default_factory=list)


@dataclass
class Actuals:
    """Farm quantities are standing kg at cutoff. Budget is total authorized cash."""
    completed: list[Day] = field(default_factory=list)
    opening_batches: dict[tuple[str, date], int] = field(default_factory=dict)
    committed_cost_paise: int = 0
    realized_revenue_paise: int = 0
    remaining_standing_kg: dict[str, int] = field(default_factory=dict)


@dataclass
class Outcome:
    status: str
    future: list[Day]
    net_paise: int | None


@dataclass
class Comparison:
    original: HarvestPlan
    completed: list[Day]
    baseline: Outcome
    revised: Outcome
    unmet: list[tuple[Allocation, int | None]]
    changed_days: list[tuple[Day, Day]]
    rescheduled_crops: list[str]
    loss_avoided_paise: int | None
    remaining_risks: list[str]


def replan(approved: HarvestPlan, farm: Farm, markets: Markets, request: OptimizeRequest,
           actuals: Actuals, event: Disruption, *, tariff: Tariff | None = None,
           time_limit_seconds: float = 10, require_full_harvest: bool = False, allow_draft: bool = False) -> Comparison:
    """Compare future operations against the executable portion of the approved commitments."""
    if not math.isfinite(time_limit_seconds) or time_limit_seconds <= 0:
        raise ValueError("Expected positive finite time limit")
    if (approved.status != "approved" and not allow_draft) or approved.farm_id != farm.id:
        raise ValueError("Expected approved plan for current farm")
    if any(row.day >= request.as_of for row in actuals.completed):
        raise ValueError("Completed activities must precede the start-of-day snapshot")
    if not request.as_of <= event.day <= request.through:
        raise ValueError("Disruption outside planning horizon")
    if any(type(x) is not int or x < 0 for x in (actuals.committed_cost_paise, actuals.realized_revenue_paise)):
        raise ValueError("Invalid committed amounts")
    farm = farm.model_copy(deep=True)
    if actuals.remaining_standing_kg.keys() - {crop.id for crop in farm.crops}:
        raise ValueError("Unknown crop in standing inventory")
    for crop in farm.crops:
        remaining_kg = actuals.remaining_standing_kg.get(crop.id, crop.quantity_kg)
        if type(remaining_kg) is not int or not 0 <= remaining_kg <= crop.quantity_kg:
            raise ValueError("Invalid remaining standing quantity")
        crop.quantity_kg = remaining_kg
    markets = markets.model_copy(deep=True)
    tariff = (tariff or Tariff()).model_copy(deep=True)
    farm.resources.operating_budget_paise -= actuals.committed_cost_paise
    affected = set(event.affected_crops or [c.id for c in farm.crops])
    if affected - {c.id for c in farm.crops}:
        raise ValueError("Unknown affected crop")
    profile = event.reductions if event.reductions is not None else {PRIMARY[event.kind]: 100}

    def remaining(amount, parameter):
        return amount * (10000 - profile.get(parameter, 0) * event.severity_pct) // 10000

    for cid in affected:
        key = cid, event.day
        previous = tariff.weather_yield_loss_pct.get(key, 0)
        tariff.weather_yield_loss_pct[key] = 100 - remaining(100 - previous, "yield")
        tariff.weather_paise_per_harvested_kg[key] = (tariff.weather_paise_per_harvested_kg.get(key, 0)
            + event.extra_cost_paise_per_harvested_kg * event.severity_pct // 100)
    for market in markets.markets:
        for quote in market.quotes:
            if quote.day == event.day and quote.crop_id in affected:
                quote.price_paise_per_kg = remaining(quote.price_paise_per_kg, "price")
                quote.demand_kg = remaining(quote.demand_kg, "demand")
    res = farm.resources
    limits = {event.day: {"workers": remaining(res.workers, "workers"),
              "truck_kg_per_day": remaining(res.truck_kg_per_day, "truck"),
              "storage_capacity_kg": remaining(res.storage.capacity_kg, "storage")}}
    promises = [a for a in approved.allocations if a.sale_day >= request.as_of]
    if any(a.sale_day > request.through for a in promises):
        raise ValueError("Horizon must cover outstanding commitments")

    def run(baseline):
        model, v, terms = build(farm, markets, request, tariff, require_full_harvest and not baseline,
                                limits, opening_batches=actuals.opening_batches)
        fulfilled = []
        if baseline:
            by_batch, by_market = defaultdict(list), defaultdict(list)
            picks = Counter()
            for a in promises:
                qty = model.new_int_var(0, a.quantity_kg, "fulfilled")
                fulfilled.append(qty)
                by_batch[a.crop_id, a.harvest_day, a.sale_day].append(qty)
                by_market[a.crop_id, a.market_id, a.sale_day].append(qty)
                picks[a.crop_id, a.harvest_day] += a.quantity_kg
            for k in by_batch.keys() | v.batches.keys():
                model.add(sum(by_batch[k]) == v.batches.get(k, (0, 0))[0])
            for k in by_market.keys() | v.sold.keys():
                model.add(sum(by_market[k]) == v.sold.get(k, 0))
            for k, var in v.harvest.items():
                model.add(var <= picks[k])
            # Preserve as many committed kg as physically possible, including loss-making sales.
            model.maximize(sum(fulfilled))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.max_time_in_seconds = time_limit_seconds
        status = solver.solve(model)
        if status == cp_model.OPTIMAL and baseline:
            model.add(sum(fulfilled) == sum(solver.value(q) for q in fulfilled))
            model.maximize(sum(net_return(t) for t in terms.values()))
            second = cp_model.CpSolver()
            if hasattr(second.parameters, "copy_from"):
                second.parameters.copy_from(solver.parameters)
            else:
                second.parameters.CopyFrom(solver.parameters)
            second_status = second.solve(model)
            if second_status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                solver, status = second, second_status
            else:
                status = cp_model.FEASIBLE
        if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            return Outcome(solver.status_name(status).lower(), [], None), []
        rows = []
        for day in terms:
            def values(mapping):
                return {k: solver.value(var) for (k, d), var in mapping.items() if d == day}
            sales = {m.id: {} for m in markets.markets}
            for (cid, mid, d), var in v.sold.items():
                if d == day and (kg := solver.value(var)):
                    sales[mid][cid] = kg
            rows.append(Day(day, values(v.harvest), values(v.workers), values(v.stored), sales, values(v.trips)))
            rows[-1].batches = {(cid, birth): (solver.value(sale), solver.value(stock))
                                for (cid, birth, d), (sale, stock) in v.batches.items() if d == day
                                and (solver.value(sale) or solver.value(stock))}
        net = actuals.realized_revenue_paise - actuals.committed_cost_paise
        net += sum(solver.value(net_return(t)) for t in terms.values())
        return Outcome(solver.status_name(status).lower(), rows, net), [solver.value(q) for q in fulfilled]

    original, fulfilled = run(True)
    revised, _ = run(False)
    unmet = [(a, a.quantity_kg - fulfilled[i] if fulfilled else None)
             for i, a in enumerate(promises) if not fulfilled or fulfilled[i] < a.quantity_kg]
    changed = [(a, b) for a, b in zip(original.future, revised.future) if a != b]
    crops = sorted({c.id for a, b in changed for c in farm.crops
                    if a.harvested_kg[c.id] != b.harvested_kg[c.id] or a.stored_kg[c.id] != b.stored_kg[c.id]
                    or any(a.sales_kg[m].get(c.id) != b.sales_kg[m].get(c.id) for m in a.sales_kg)})
    risks = ["Disruption severity and effects are scenario assumptions."]
    if unmet:
        risks.append("Approved commitments could not all be reproduced in the disrupted baseline.")
    if revised.future:
        for crop in farm.crops:
            left = crop.quantity_kg - sum(row.harvested_kg[crop.id] for row in revised.future)
            if left:
                risks.append(f"{crop.id}: {left} kg remain unharvested at horizon end.")
    if revised.net_paise is None:
        risks.append(f"No revised allocation available ({revised.status}).")
    delta = None if original.net_paise is None or revised.net_paise is None else revised.net_paise - original.net_paise
    return Comparison(approved, actuals.completed, original, revised, unmet, changed, crops, delta, risks)
