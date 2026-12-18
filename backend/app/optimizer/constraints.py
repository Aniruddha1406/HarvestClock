"""Per-day flow, capacity and cost equations. Keys use shared IDs and local dates."""
from dataclasses import dataclass, field
from datetime import date, timedelta
from ortools.sat.python import cp_model

from ..models.v1 import Farm, Markets, OptimizeRequest
from .profit import Tariff, cash_cost, financial_terms, net_return, rate_charge, sales_revenue


@dataclass
class Decisions:
    harvest: dict = field(default_factory=dict)
    workers: dict = field(default_factory=dict)
    stored: dict = field(default_factory=dict)
    sold: dict = field(default_factory=dict)
    trips: dict = field(default_factory=dict)
    batches: dict = field(default_factory=dict)
    requirements: dict = field(default_factory=dict)


def surviving(model, kg, loss_pct, limit, name):
    if not loss_pct:
        return kg
    result = model.new_int_var(0, limit, name)
    model.add_division_equality(result, kg * (100 - loss_pct), 100)
    return result


def capacity_units(model, quantity, rate, available, name):
    """Exactly ceil(quantity/rate) units, including zero for an empty load."""
    units = model.new_int_var(0, available, name)
    model.add(quantity <= rate * units)
    model.add(quantity >= rate * units - rate + 1)
    return units


def build(
    farm: Farm,
    markets: Markets,
    request: OptimizeRequest,
    tariff: Tariff,
    require_full_harvest: bool,
    daily_resource_limits: dict[date, dict[str, int]] | None = None,
    harvest_limits: dict[tuple[str, date], int] | None = None,
    opening_batches: dict[tuple[str, date], int] | None = None,
):
    if farm.id != request.farm_id or markets.farm_id != farm.id:
        raise ValueError("Farm, markets and request must refer to the same farm")
    crops = {crop.id: crop for crop in farm.crops}
    if len(crops) != len(farm.crops) or len({m.id for m in markets.markets}) != len(markets.markets):
        raise ValueError("Duplicate crop or market ID")
    configured = (set(tariff.storage_incompatible) | tariff.shelf_life_days.keys()
                  | tariff.overnight_spoilage_pct.keys()
                  | {cid for cid, _ in tariff.weather_paise_per_harvested_kg}
                  | {cid for cid, _ in tariff.weather_yield_loss_pct})
    if configured - crops.keys():
        raise ValueError("Unknown crop in planning assumptions")
    days = [request.as_of + timedelta(days=i) for i in range((request.through - request.as_of).days + 1)]
    daily_resource_limits = daily_resource_limits or {}
    harvest_limits = harvest_limits or {}
    if set(daily_resource_limits) - set(days):
        raise ValueError("Daily resource limits must refer to a planning day")
    if any(cid not in crops or day not in days for cid, day in harvest_limits):
        raise ValueError("Harvest limits must refer to a farm crop and planning day")
    opening_batches = opening_batches or {}
    if any(cid not in crops or birth >= days[0] or type(kg) is not int or kg <= 0
           for (cid, birth), kg in opening_batches.items()):
        raise ValueError("Invalid opening inventory")
    model = cp_model.CpModel()
    v = Decisions()
    quotes = {}
    for market in markets.markets:
        for quote in market.quotes:
            key = (quote.crop_id, market.id, quote.day)
            if quote.crop_id not in crops or key in quotes:
                raise ValueError(f"Unknown crop or duplicate market quote: {key}")
            quotes[key] = quote
    resource = farm.resources
    payload = tariff.payload_kg or max(1, resource.truck_kg_per_day)
    costs = {}
    for i, day in enumerate(days):
        limits = daily_resource_limits.get(day, {})
        workers_capacity = limits.get("workers", resource.workers)
        truck_capacity = limits.get("truck_kg_per_day", resource.truck_kg_per_day)
        storage_capacity = limits.get("storage_capacity_kg", resource.storage.capacity_kg)
        if (
            not 0 <= workers_capacity <= resource.workers
            or not 0 <= truck_capacity <= resource.truck_kg_per_day
            or not 0 <= storage_capacity <= resource.storage.capacity_kg
        ):
            raise ValueError("Daily resource limits must be within the farm's resource capacities")
        for cid, crop in crops.items():
            key = cid, day
            limit = crop.quantity_kg if crop.window_start <= day <= crop.window_end else 0
            limit = min(limit, harvest_limits.get(key, crop.quantity_kg))
            harvested = model.new_int_var(0, limit, f"harvest_{cid}_{day}")
            v.harvest[key] = harvested
            v.workers[key] = capacity_units(model, harvested, crop.kg_per_worker_day,
                                           workers_capacity, f"workers_{cid}_{day}")
            opening_dates = [birth for c, birth in opening_batches if c == cid]
            stock_bound = crop.quantity_kg + sum(opening_batches[cid, b] for b in opening_dates)
            closing = model.new_int_var(0, min(storage_capacity, stock_bound),
                                        f"inventory_{cid}_{day}")
            v.stored[key] = closing
            deliveries = []
            for market in markets.markets:
                sale_key = cid, market.id, day
                quote = quotes.get(sale_key)
                if quote is not None and quote.demand_kg:
                    sold = model.new_int_var(0, min(quote.demand_kg, stock_bound,
                                                    truck_capacity), f"sold_{sale_key}")
                    deliveries.append(sold)
                    v.sold[sale_key] = sold
            batch_sales, batch_stocks = [], []
            for birth in opening_dates + days[:i + 1]:
                if birth not in opening_dates and not crop.window_start <= birth <= crop.window_end:
                    continue
                age = (day - birth).days
                life = tariff.shelf_life_days.get(cid, len(days) + (days[0] - min(opening_dates or [days[0]])).days)
                if age >= life or (age and cid in tariff.storage_incompatible):
                    if i == 0 and birth in opening_dates:
                        model.add(False)  # Opening stock cannot be disposed of silently.
                    continue
                prior = v.batches[cid, birth, days[i - 1]][1] if age and i else harvested
                if birth in opening_dates and i == 0:
                    prior = opening_batches[cid, birth]
                loss = (tariff.overnight_spoilage_pct.get(cid, 0) if age and (i or birth not in opening_dates) else
                        (0 if birth in opening_dates else tariff.weather_yield_loss_pct.get(key, 0)))
                available = surviving(model, prior, loss, stock_bound, f"usable_{cid}_{birth}_{day}")
                can_store = day < days[-1] and age + 1 < life and cid not in tariff.storage_incompatible
                stock = model.new_int_var(0, min(storage_capacity, stock_bound)
                                          if can_store else 0, f"stock_{cid}_{birth}_{day}")
                sold = model.new_int_var(0, stock_bound, f"dispatch_{cid}_{birth}_{day}")
                model.add(stock + sold == available)
                v.batches[cid, birth, day] = sold, stock
                batch_sales.append(sold)
                batch_stocks.append(stock)
            model.add(sum(batch_sales) == sum(deliveries))
            model.add(closing == sum(batch_stocks))
        sold_today = {key: var for key, var in v.sold.items() if key[2] == day}
        for market in markets.markets:
            load = sum(var for (_, mid, _), var in sold_today.items() if mid == market.id)
            max_trips = (truck_capacity + payload - 1) // payload
            v.trips[market.id, day] = capacity_units(model, load, payload, max_trips,
                                                     f"trips_{market.id}_{day}")
        model.add(sum(v.workers[cid, day] for cid in crops) <= workers_capacity)
        inventory = sum(v.stored[cid, day] for cid in crops)
        model.add(inventory <= storage_capacity)
        shipped = sum(sold_today.values())
        if tariff.max_trips_per_day is not None:
            model.add(sum(v.trips[m.id, day] for m in markets.markets) <= tariff.max_trips_per_day)
        model.add(shipped <= truck_capacity)
        revenue = sum(sales_revenue(var, quotes[key].price_paise_per_kg)
                      for key, var in sold_today.items())
        costs[day] = financial_terms(
            sum(v.harvest[cid, day] for cid in crops), inventory, shipped,
            sum(v.trips[m.id, day] for m in markets.markets), revenue,
            resource.storage.cost_paise_per_kg_day,
            sum(rate_charge(v.harvest[cid, day], tariff.weather_paise_per_harvested_kg.get((cid, day), 0))
                for cid in crops), tariff)
    for cid, crop in crops.items():
        picked = sum(v.harvest[cid, day] for day in days)
        model.add(picked <= crop.quantity_kg)
        if require_full_harvest:
            required = model.new_bool_var(f"full_{cid}")
            model.add(picked == crop.quantity_kg).only_enforce_if(required)
            model.add_assumption(required)
            v.requirements[required.index] = cid
    model.add(sum(cash_cost(terms) for terms in costs.values()) <= resource.operating_budget_paise)
    model.maximize(sum(net_return(terms) for terms in costs.values()))
    return model, v, costs
