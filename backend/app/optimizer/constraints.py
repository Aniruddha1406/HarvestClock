"""Per-day flow, capacity and cost equations. Keys use shared IDs and local dates."""
from dataclasses import dataclass, field
from datetime import timedelta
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


def capacity_units(model, quantity, rate, available, name):
    """Exactly ceil(quantity/rate) units, including zero for an empty load."""
    units = model.new_int_var(0, available, name)
    model.add(quantity <= rate * units)
    model.add(quantity >= rate * units - rate + 1)
    return units


def build(farm: Farm, markets: Markets, request: OptimizeRequest, tariff: Tariff,
          require_full_harvest: bool):
    if farm.id != request.farm_id or markets.farm_id != farm.id:
        raise ValueError("Farm, markets and request must refer to the same farm")
    crops = {crop.id: crop for crop in farm.crops}
    if len(crops) != len(farm.crops) or len({m.id for m in markets.markets}) != len(markets.markets):
        raise ValueError("Duplicate crop or market ID")
    if any(cid not in crops for cid, _ in tariff.weather_paise_per_harvested_kg):
        raise ValueError("Unknown crop in weather-loss input")
    days = [request.as_of + timedelta(days=i) for i in range((request.through - request.as_of).days + 1)]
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
        for cid, crop in crops.items():
            key = cid, day
            limit = crop.quantity_kg if crop.window_start <= day <= crop.window_end else 0
            harvested = model.new_int_var(0, limit, f"harvest_{cid}_{day}")
            v.harvest[key] = harvested
            v.workers[key] = capacity_units(model, harvested, crop.kg_per_worker_day,
                                           resource.workers, f"workers_{cid}_{day}")
            closing = model.new_int_var(0, min(resource.storage.capacity_kg, crop.quantity_kg),
                                        f"inventory_{cid}_{day}")
            v.stored[key] = closing
            deliveries = []
            for market in markets.markets:
                sale_key = cid, market.id, day
                quote = quotes.get(sale_key)
                if quote is not None and quote.demand_kg:
                    sold = model.new_int_var(0, min(quote.demand_kg, crop.quantity_kg,
                                                    resource.truck_kg_per_day), f"sold_{sale_key}")
                    deliveries.append(sold)
                    v.sold[sale_key] = sold
            opening = v.stored[cid, days[i - 1]] if i else 0
            model.add(closing == opening + harvested - sum(deliveries))
            if day == days[-1]:
                model.add(closing == 0)
        sold_today = {key: var for key, var in v.sold.items() if key[2] == day}
        for market in markets.markets:
            load = sum(var for (_, mid, _), var in sold_today.items() if mid == market.id)
            max_trips = (resource.truck_kg_per_day + payload - 1) // payload
            v.trips[market.id, day] = capacity_units(model, load, payload, max_trips,
                                                     f"trips_{market.id}_{day}")
        model.add(sum(v.workers[cid, day] for cid in crops) <= resource.workers)
        inventory = sum(v.stored[cid, day] for cid in crops)
        model.add(inventory <= resource.storage.capacity_kg)
        shipped = sum(sold_today.values())
        model.add(shipped <= resource.truck_kg_per_day)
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
        model.add(picked == crop.quantity_kg if require_full_harvest else picked <= crop.quantity_kg)
    model.add(sum(cash_cost(terms) for terms in costs.values()) <= resource.operating_budget_paise)
    model.maximize(sum(net_return(terms) for terms in costs.values()))
    return model, v, costs
