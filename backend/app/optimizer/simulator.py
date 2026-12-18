"""Compare constrained whole-farm plans against a common frozen snapshot."""
from collections.abc import Mapping, Iterator
from dataclasses import dataclass
from datetime import date
from pydantic import Field

from ..models.v1 import (AIExplanation, Amount, DTO, Farm, Markets, OptimizeRequest,
                         FeasibleStrategy, InfeasibleStrategy, SimulateRequest, Simulation, Source)
from .profit import Tariff
from .scheduler import SolverResult, solve


class SimulationAssumptions(DTO):
    """Overrides apply equally to every alternative. Prices are selected-market paise/kg."""
    prices_by_day: dict[date, Amount] = Field(default_factory=dict)
    workers: Amount | None = None
    storage_paise_per_kg_night: Amount | None = None


@dataclass
class Comparison(Mapping[str, SolverResult]):
    request: SimulateRequest
    source: Source
    strategies: dict[str, SolverResult]
    assumed_risks: dict[str, list[str]]
    reference_strategy: str | None
    # For each strategy: changed day/crop rows relative to the reference.
    other_crop_changes: dict[str, list[dict] | None]

    def __getitem__(self, key: str) -> SolverResult:
        return self.strategies[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.strategies)

    def __len__(self) -> int:
        return len(self.strategies)

    def to_v1(self) -> Simulation:
        """Serialize each strategy independently, preserving actual solver failures."""
        returns = {}
        reasons = []
        for name, result in self.items():
            label = {"harvest_now": "Harvest Now", "wait": "Wait", "store": "Harvest & Store"}.get(name, name)
            amounts = result.amounts_paise
            if result.status == "infeasible":
                reason = "; ".join(result.conflicts) or "This option does not fit your current farm or market limits."
                returns[name] = InfeasibleStrategy(status="infeasible", reason=reason[:2000])
                reasons.append(f"{label}: not possible ({reason})"[:2000])
                continue
            if result.status == "unknown":
                raise TimeoutError(f"Simulation took too long for {label}. Try a shorter waiting period.")
            if amounts is None:
                raise RuntimeError(f"Unexpected simulation solver status for {name}: {result.status}")
            returns[name] = FeasibleStrategy(status="feasible", revenue_paise=amounts["revenue"],
                                             cost_paise=amounts["cost"], net_paise=amounts["net"])
            net_inr = amounts["net"] / 100
            reasons.append(f"{label}: estimated net earnings ₹{net_inr:,.0f}.")
        return Simulation(request=self.request, source=self.source, **returns,
                          explanation=AIExplanation(generator="rules", summary="Comparison of Harvest Now, Wait, and Harvest & Store using your farm capacity and market prices.",
                                                    reasons=reasons, assumptions=["Weather loss and scenario prices are planning assumptions, not guarantees."] + ([f"Testing {self.request.scenario_quantity_kg} kg of the selected crop; the remaining kg stay in the field for a later plan."] if self.request.scenario_quantity_kg else [])))


def _changes(reference, alternative, selected):
    changes = []
    for before, after in zip(reference.schedule, alternative.schedule, strict=True):
        for cid in sorted(before.harvested_kg.keys() - {selected}):
            sales = {mid: after.sales_kg[mid].get(cid, 0) - load.get(cid, 0)
                     for mid, load in before.sales_kg.items()}
            quantities = {field: getattr(after, field)[cid] - getattr(before, field)[cid]
                          for field in ("harvested_kg", "workers", "stored_kg", "weather_loss_kg", "spoilage_kg")}
            if any(quantities.values()) or any(sales.values()):
                changes.append(dict(day=after.day, crop_id=cid, **quantities, sales_delta_kg=sales))
    return changes


def simulate(farm: Farm, markets: Markets, request: SimulateRequest, *,
             tariff: Tariff | None = None, assumptions: SimulationAssumptions | None = None,
             through: date | None = None, time_limit_seconds: float = 10.0) -> Comparison:
    """Waiting duration is compare_day minus as_of. Include every lot's window by default."""
    if request.farm_id != farm.id or markets.farm_id != farm.id:
        raise ValueError("Mismatched farm IDs")
    now, later = request.as_of, request.compare_day
    if later <= now or (through is not None and through < later):
        raise ValueError("Choose a later comparison day within the planning horizon")
    farm = farm.model_copy(deep=True)
    crop = next((c for c in farm.crops if c.id == request.crop_id), None)
    market = next((m for m in markets.markets if m.id == request.market_id), None)
    if crop is None or market is None:
        raise ValueError("Unknown crop or market")
    if request.scenario_quantity_kg is not None:
        quantity = request.scenario_quantity_kg
        if quantity > crop.quantity_kg:
            raise ValueError("Scenario quantity exceeds the standing crop lot")
        if quantity < crop.quantity_kg:
            # Keep the unselected kg in the field for subsequent planning. Allowing
            # a duplicate quote for a second lot would double shared market demand.
            crop.quantity_kg = quantity
    inputs = assumptions or SimulationAssumptions()
    policy = tariff or Tariff()
    resource = farm.resources
    if inputs.workers is not None:
        resource.workers = inputs.workers
    if inputs.storage_paise_per_kg_night is not None:
        resource.storage.cost_paise_per_kg_day = inputs.storage_paise_per_kg_night
    horizon = OptimizeRequest(farm_id=farm.id, as_of=now,
                              through=through or max(later, max(c.window_end for c in farm.crops)))
    results, risks = {}, {}
    for name, pick, sell in [("harvest_now", now, now), ("wait", later, later), ("store", now, later)]:
        offers = []
        for m in markets.markets:
            quotes = []
            for q in m.quotes:
                if q.crop_id == crop.id:
                    if m.id != market.id or q.day != sell:
                        continue
                    if sell in inputs.prices_by_day:
                        q = q.model_copy(update={"price_paise_per_kg": inputs.prices_by_day[sell]})
                quotes.append(q)
            if quotes:
                offers.append(m.model_copy(update={"quotes": quotes}))
        nights = (sell - pick).days
        loss = policy.weather_yield_loss_pct.get((crop.id, pick), 0)
        usable = crop.quantity_kg * (100 - loss) // 100
        spoilage = policy.overnight_spoilage_pct.get(crop.id, 0)
        risks[name] = []
        if loss:
            risks[name].append(f"Assumed harvest yield loss on {pick}: {loss}%.")
        penalty = policy.weather_paise_per_harvested_kg.get((crop.id, pick), 0)
        if penalty:
            risks[name].append(f"Assumed weather penalty: {penalty} paise per harvested kg.")
        if nights:
            risks[name].append(f"Storage exposure: {nights} nights at {spoilage}% assumed loss per night.")
        reasons = []
        if not crop.window_start <= pick <= crop.window_end:
            reasons.append(
                f"{pick} falls outside {crop.name}'s harvest window ({crop.window_start} to {crop.window_end}). "
                "Choose dates inside this window."
            )
        max_pick_kg = resource.workers * crop.kg_per_worker_day
        if crop.quantity_kg > max_pick_kg:
            needed_workers = (crop.quantity_kg + crop.kg_per_worker_day - 1) // crop.kg_per_worker_day
            reasons.append(
                f"Not enough workers to pick {crop.quantity_kg} kg in one day on {pick} "
                f"(needs {needed_workers} workers at {crop.kg_per_worker_day} kg/worker/day; {resource.workers} available). "
                f"Try increasing available workers to {needed_workers} or testing up to {max_pick_kg} kg."
            )
        if nights and (usable > resource.storage.capacity_kg or not resource.storage.capacity_kg):
            if not resource.storage.capacity_kg:
                reasons.append(
                    f"Cold storage has 0 kg capacity, so {usable} kg cannot be stored overnight. "
                    "Add cold storage capacity or choose Harvest Now / Wait."
                )
            else:
                reasons.append(
                    f"Your storage can hold only {resource.storage.capacity_kg} kg (lot is {usable} kg). "
                    "Reduce the quantity or increase storage capacity."
                )
        if nights and crop.id in policy.storage_incompatible:
            reasons.append(f"{crop.name} cannot be kept in cold storage overnight.")
        if nights >= policy.shelf_life_days.get(crop.id, nights + 1):
            reasons.append(f"{crop.name} would spoil before the sale date ({sell}). Choose an earlier comparison date.")
        storage_kg_nights = 0
        for _ in range(nights):
            storage_kg_nights += usable
            usable = usable * (100 - spoilage) // 100
        sale_quotes = [q for q in market.quotes if q.crop_id == crop.id and q.day == sell]
        demand = sum(q.demand_kg for q in sale_quotes)
        if not sale_quotes:
            reasons.append(
                f"No market quote for {crop.name} on {sell}. "
                "Enter an expected market price (₹/kg) above to test this date."
            )
        elif not usable:
            reasons.append(
                f"With {loss}% harvest-day loss, 0 kg of {crop.name} remains to sell on {sell}. "
                "Lower the expected harvest-day loss (%) to see returns."
            )
        elif demand < usable:
            reasons.append(
                f"Market demand on {sell} is {demand} kg, which is less than your {usable} kg lot. "
                f"Try testing up to {demand} kg."
            )
        payload = policy.payload_kg or max(1, resource.truck_kg_per_day)
        trips = (usable + payload - 1) // payload
        if usable > resource.truck_kg_per_day or (policy.max_trips_per_day is not None and trips > policy.max_trips_per_day):
            reasons.append(
                f"Truck capacity ({resource.truck_kg_per_day} kg/day) cannot carry {usable} kg on {sell}. "
                f"Try testing up to {resource.truck_kg_per_day} kg."
            )
        minimum_cost = (crop.quantity_kg * policy.harvest_paise_per_kg + usable * policy.transport_paise_per_kg
                        + trips * policy.dispatch_paise_per_trip + storage_kg_nights * resource.storage.cost_paise_per_kg_day)
        if minimum_cost > resource.operating_budget_paise:
            reasons.append(
                f"Estimated handling and storage cost (₹{minimum_cost / 100:,.0f}) exceeds your operating budget "
                f"(₹{resource.operating_budget_paise / 100:,.0f}). Try a smaller test quantity or lower storage cost."
            )
        if reasons:
            results[name] = SolverResult("infeasible", 0.0, [], None, None, conflicts=reasons)
        else:
            results[name] = solve(farm, markets.model_copy(update={"markets": offers}), horizon,
                                  tariff=policy, required_harvest=(crop.id, pick), time_limit_seconds=time_limit_seconds)
            # A filtered market may have no eligible quotes for this strategy.
            for row in results[name].schedule:
                for m in markets.markets:
                    row.sales_kg.setdefault(m.id, {})
                    row.trips.setdefault(m.id, 0)
    reference = next((name for name, result in results.items() if result.schedule), None)
    changes = {name: _changes(results[reference], result, crop.id) if reference and result.schedule else None
               for name, result in results.items()}
    source = "demo" if farm.source == "demo" or any(c.source == "demo" for c in farm.crops) or any(
        m.source == "demo" for m in markets.markets) else "live"
    return Comparison(request, source, results, risks, reference, changes)
