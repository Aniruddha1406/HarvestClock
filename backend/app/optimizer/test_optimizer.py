import json
import pytest
from datetime import date, timedelta
from pathlib import Path

from backend.app.models.v1 import Farm, Markets, OptimizeRequest, SimulateRequest
from backend.app.optimizer.profit import Tariff
from backend.app.optimizer.scheduler import solve
from backend.app.optimizer.simulator import simulate

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"
D = date(2026, 12, 19)


def fixture(name, model):
    return model.model_validate_json((FIXTURES / name).read_bytes())


def example():
    farm = fixture("get_farm.response.json", Farm)
    markets = fixture("get_markets.response.json", Markets)
    return farm, markets, fixture("optimize.request.json", OptimizeRequest)


def tiny():
    farm, markets, _ = example()
    crop = farm.crops[0]
    crop.quantity_kg = 5
    crop.kg_per_worker_day = 3
    crop.window_start = crop.window_end = D
    farm.crops = [crop]
    farm.resources.storage.cost_paise_per_kg_day = 2
    farm.resources.storage.capacity_kg = 3
    markets.markets = markets.markets[:1]
    market = markets.markets[0]
    quote = market.quotes[0]
    market.quotes = [quote.model_copy(update={"crop_id": crop.id, "day": day,
                     "price_paise_per_kg": price, "demand_kg": 5})
                     for day, price in [(D, 12), (D + timedelta(days=1), 20)]]
    return farm, markets, OptimizeRequest(farm_id=farm.id, as_of=D, through=D + timedelta(days=1))


def test_inventory_and_profit():
    farm, markets, req = tiny()
    tariff = Tariff(harvest_paise_per_kg=2, transport_paise_per_kg=1,
                    payload_kg=2, dispatch_paise_per_trip=1,
                    weather_paise_per_harvested_kg={(farm.crops[0].id, D): 1})
    result = solve(farm, markets, req, tariff=tariff)
    assert result.status == "optimal"
    assert result.amounts_paise == dict(revenue=84, harvest=10, transport=8, storage=6,
                                       weather=5, cost=29, net=55)
    first, last = result.schedule
    assert first.workers == {"potato": 2}
    assert first.stored_kg == {"potato": 3} and last.stored_kg == {"potato": 0}
    assert first.trips == {"m0": 1} and last.trips == {"m0": 2}


def test_daily_crisis_limits_apply_only_on_the_event_day():
    farm, markets, req = tiny()
    crop = farm.crops[0]
    crop.window_end = req.through
    market = markets.markets[0]
    market.quotes[0].price_paise_per_kg = 2000
    market.quotes[1].price_paise_per_kg = 1500

    baseline = solve(farm, markets, req)
    weather_crisis = solve(
        farm,
        markets,
        req,
        harvest_limits={(crop.id, D): crop.quantity_kg // 2},
    )
    worker_crisis = solve(farm, markets, req, daily_resource_limits={D: {"workers": 0}})

    assert baseline.schedule[0].harvested_kg[crop.id] == crop.quantity_kg
    assert weather_crisis.schedule[0].harvested_kg[crop.id] <= crop.quantity_kg // 2
    assert weather_crisis.schedule[1].harvested_kg[crop.id] > 0
    assert worker_crisis.schedule[0].harvested_kg[crop.id] == 0
    assert worker_crisis.schedule[1].harvested_kg[crop.id] > 0


def test_budget_partial_or_infeasible_and_unknown():
    farm, markets, req = tiny()
    farm.resources.operating_budget_paise = 2
    tariff = Tariff(harvest_paise_per_kg=2, transport_paise_per_kg=0)
    partial = solve(farm, markets, req, tariff=tariff)
    assert partial.unharvested_kg == {"potato": 4}
    impossible = solve(farm, markets, req, tariff=tariff, require_full_harvest=True)
    assert (impossible.status, impossible.schedule, impossible.amounts_paise) == ("infeasible", [], None)
    assert solve(farm, markets, req, time_limit_seconds=0).status == "unknown"


def test_competing_markets_and_resources():
    farm, markets, req = tiny()
    farm.resources.workers = 1
    farm.resources.truck_kg_per_day = 2
    market = markets.markets[0]
    markets.markets.append(market.model_copy(update={"id": "other", "quotes": [
        market.quotes[0].model_copy(update={"demand_kg": 1, "price_paise_per_kg": 1000})]}))
    req.through = D
    result = solve(farm, markets, req, tariff=Tariff(harvest_paise_per_kg=0, transport_paise_per_kg=0))
    assert result.schedule[0].sales_kg == {"m0": {"potato": 1}, "other": {"potato": 1}}
    assert result.amounts_paise["net"] == 1012


def test_weather_changes_picking_day():
    farm, markets, req = tiny()
    farm.crops[0].window_end = req.through
    markets.markets[0].quotes[1].price_paise_per_kg = 11
    result = solve(farm, markets, req, tariff=Tariff(harvest_paise_per_kg=0,
                   transport_paise_per_kg=0, weather_paise_per_harvested_kg={("potato", D): 10}))
    assert result.schedule[1].harvested_kg == {"potato": 5}
    assert result.amounts_paise["net"] == 55


def test_demo_simulation_matches_frozen_paise():
    farm, markets, _ = example()
    req = fixture("simulate.request.json", SimulateRequest)
    expected = json.loads((FIXTURES / "simulate.response.json").read_bytes())
    # Frozen v1 example prices a farm containing just the tomato lot.
    farm.crops = [c for c in farm.crops if c.id == req.crop_id]
    for market in markets.markets:
        market.quotes = [q for q in market.quotes if q.crop_id == req.crop_id]
    for name, result in simulate(farm, markets, req).items():
        assert result.status == "optimal"
        for key in ["revenue", "cost", "net"]:
            assert result.amounts_paise[key] == expected[name][key + "_paise"]


def test_demo_farm():
    farm, markets, req = example()
    result = solve(farm, markets, req, require_full_harvest=True)
    assert result.status in {"feasible", "optimal"}
    assert sum(result.unharvested_kg.values()) == 0
    assert sum(sum(d.harvested_kg.values()) for d in result.schedule) == 4900
    assert result.amounts_paise["net"] >= 15180000
    assert result.objective_bound_paise >= result.amounts_paise["net"]


def free(**kwargs):
    return Tariff(harvest_paise_per_kg=0, transport_paise_per_kg=0, **kwargs)


def test_zero_workers_and_storage():
    farm, markets, req = tiny()
    farm.resources.workers = 0
    farm.resources.storage.capacity_kg = 0
    assert solve(farm, markets, req, tariff=free()).unharvested_kg == {"potato": 5}
    result = solve(farm, markets, req, tariff=free(), require_full_harvest=True)
    assert result.status == "infeasible" and "potato" in result.conflicts[0]
    farm.resources.workers = 2
    result = solve(farm, markets, req, tariff=free())
    assert result.schedule[0].sales_kg["m0"] == {"potato": 5}


def test_competing_crops_share_workers_and_trips():
    farm, markets, req = tiny()
    req.through = D
    farm.resources.workers = 2
    crop = farm.crops[0].model_copy(update={"id": "peas", "kg_per_worker_day": 2})
    farm.crops.append(crop)
    market = markets.markets[0]
    market.quotes[0].demand_kg = 2
    markets.markets.append(market.model_copy(update={"id": "other", "quotes": [
        market.quotes[0].model_copy(update={"crop_id": "peas", "price_paise_per_kg": 19, "demand_kg": 5})]}))
    policy = free(payload_kg=3, max_trips_per_day=1, dispatch_paise_per_trip=3)
    result = solve(farm, markets, req, tariff=policy)
    assert result.schedule[0].sales_kg == {"m0": {}, "other": {"peas": 3}}
    assert result.schedule[0].workers == {"potato": 0, "peas": 2}
    assert result.amounts_paise["net"] == 54
    assert solve(farm, markets, req, tariff=policy, require_full_harvest=True).status == "infeasible"


def test_batch_expiry_prevents_relabelling_old_inventory():
    farm, markets, req = tiny()
    crop = farm.crops[0]
    crop.window_end = req.through
    req.through += timedelta(days=1)
    crop.kg_per_worker_day = 2
    farm.resources.workers = 1
    markets.markets[0].quotes = [markets.markets[0].quotes[1].model_copy(update={"day": req.through})]
    result = solve(farm, markets, req, tariff=free(shelf_life_days={"potato": 2}))
    assert result.schedule[-1].batches == {("potato", crop.window_end): (2, 0)}
    assert result.unharvested_kg == {"potato": 3}
    result = solve(farm, markets, req, tariff=free(storage_incompatible={"potato"}))
    assert result.unharvested_kg == {"potato": 5}


def test_weather_and_overnight_losses_and_independent_replay():
    from .validation import validate_result
    farm, markets, req = tiny()
    markets.markets[0].quotes.pop(0)
    farm.resources.storage.capacity_kg = 5
    tariff = free(weather_yield_loss_pct={("potato", D): 20}, overnight_spoilage_pct={"potato": 25})
    result = solve(farm, markets, req, tariff=tariff, require_full_harvest=True)
    first, last = result.schedule
    assert first.weather_loss_kg == {"potato": 1} and first.storage_used_kg == 4
    assert last.transport_used_kg == 3 and last.spoilage_kg == {"potato": 1}
    assert result.unsold_kg == {"potato": 2}
    assert result.amounts_paise["net"] == 60 - 8
    last.sales_kg["m0"]["potato"] += 1
    with pytest.raises(ValueError, match="reconciliation"):
        validate_result(result, farm, markets, req, tariff, True)
