"""Replay a reported schedule in whole kg and paise without solver variables."""
from collections import Counter
from datetime import timedelta


def check(condition, message):
    if not condition:
        raise ValueError(f"Invalid solver allocation: {message}")


def validate_result(result, farm, markets, request, tariff, full=False):
    limits = farm.resources
    payload = tariff.payload_kg or max(1, limits.truck_kg_per_day)
    quotes = {(m.id, q.crop_id, q.day): q for m in markets.markets for q in m.quotes}
    crops = {crop.id: crop for crop in farm.crops}
    market_ids = {m.id for m in markets.markets}
    picked, sold_total = Counter(), Counter()
    previous = {}
    totals = dict.fromkeys(("revenue", "harvest", "transport", "storage", "weather"), 0)
    check(len(result.schedule) == (request.through - request.as_of).days + 1, "horizon")
    for i, row in enumerate(result.schedule):
        day = request.as_of + timedelta(days=i)
        check(row.day == day, "date order")
        for column in (row.harvested_kg, row.workers, row.stored_kg, row.weather_loss_kg, row.spoilage_kg):
            check(column.keys() == crops.keys(), "crop IDs")
        check(row.sales_kg.keys() == row.trips.keys() == market_ids, "market IDs")
        sales = Counter()
        for market, load in row.sales_kg.items():
            for cid, kg in load.items():
                quote = quotes.get((market, cid, day))
                check(quote and type(kg) is int and 0 < kg <= quote.demand_kg, "market demand")
                totals["revenue"] += kg * quote.price_paise_per_kg
                sales[cid] += kg
            check(row.trips[market] == (sum(load.values()) + payload - 1) // payload, "vehicle payload")
        trips = sum(row.trips.values())
        check(tariff.max_trips_per_day is None or trips <= tariff.max_trips_per_day, "shared trip limit")
        check(sum(sales.values()) <= limits.truck_kg_per_day, "daily transport")
        totals["transport"] += sum(sales.values()) * tariff.transport_paise_per_kg + trips * tariff.dispatch_paise_per_trip
        available = {}
        spoiled = Counter()
        for (cid, birth), opening in previous.items():
            usable = opening * (100 - tariff.overnight_spoilage_pct.get(cid, 0)) // 100
            available[cid, birth] = usable
            spoiled[cid] += opening - usable
        for cid, crop in crops.items():
            kg = row.harvested_kg[cid]
            check(type(kg) is int and kg >= 0 and (not kg or crop.window_start <= day <= crop.window_end), "harvest window")
            check(row.workers[cid] == (kg + crop.kg_per_worker_day - 1) // crop.kg_per_worker_day, "productivity")
            usable = kg * (100 - tariff.weather_yield_loss_pct.get((cid, day), 0)) // 100
            available[cid, day] = usable
            check(row.weather_loss_kg[cid] == kg - usable and row.spoilage_kg[cid] == spoiled[cid], "loss balance")
            picked[cid] += kg
            totals["harvest"] += kg * tariff.harvest_paise_per_kg
            totals["weather"] += kg * tariff.weather_paise_per_harvested_kg.get((cid, day), 0)
        dispatched, stored = Counter(), Counter()
        previous = {}
        check(row.batches.keys() <= available.keys(), "unavailable batch")
        for batch, usable in available.items():
            cid, birth = batch
            sale, stock = row.batches.get(batch, (0, 0))
            check(all(type(q) is int and q >= 0 for q in (sale, stock)) and sale + stock == usable, "batch balance")
            life = tariff.shelf_life_days.get(cid, len(result.schedule))
            age = (day - birth).days
            check(not sale or age < life, "expired sale")
            check(not stock or (cid not in tariff.storage_incompatible and age + 1 < life), "storage eligibility")
            if stock:
                previous[batch] = stock
            dispatched[cid] += sale
            stored[cid] += stock
        check(dispatched == sales and stored == Counter(row.stored_kg), "dispatch or inventory reconciliation")
        check(sum(stored.values()) <= limits.storage.capacity_kg and sum(row.workers.values()) <= limits.workers, "shared capacity")
        totals["storage"] += sum(stored.values()) * limits.storage.cost_paise_per_kg_day
        sold_total.update(sales)
    check(not previous, "terminal inventory")
    for cid, crop in crops.items():
        left = crop.quantity_kg - picked[cid]
        check(left >= 0 and (not full or not left) and result.unharvested_kg[cid] == left, "available harvest")
        check(result.unsold_kg[cid] == picked[cid] - sold_total[cid], "unsold quantity")
    cash = totals["harvest"] + totals["storage"] + totals["transport"]
    check(cash <= limits.operating_budget_paise, "operational budget")
    totals["cost"] = cash + totals["weather"]
    totals["net"] = totals["revenue"] - totals["cost"]
    check(totals == result.amounts_paise, "financial reconciliation")
    trips_used = sum(sum(row.trips.values()) for row in result.schedule)
    check(result.operating_costs_paise == {
        "harvest": totals["harvest"], "storage": totals["storage"],
        "variable_transport": sum(sold_total.values()) * tariff.transport_paise_per_kg,
        "fixed_dispatch": trips_used * tariff.dispatch_paise_per_trip,
    }, "itemized operating costs")
