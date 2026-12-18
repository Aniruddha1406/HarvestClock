from datetime import timedelta
import pytest

from ..models.v1 import HarvestPlan, Allocation, Returns
from .crisis import Actuals, Disruption, replan
from .profit import Tariff
from .scheduler import Day
from .test_optimizer import tiny, D

FREE = Tariff(harvest_paise_per_kg=0, transport_paise_per_kg=0)


def setup():
    farm, markets, req = tiny()
    totals = Returns(revenue_paise=60, cost_paise=0, net_paise=60)
    allocation = Allocation(crop_id="potato", market_id="m0", harvest_day=D, sale_day=D,
                            quantity_kg=5, workers=2, **totals.model_dump())
    plan = HarvestPlan(id="original", farm_id=farm.id, status="approved", source="demo",
                       allocations=[allocation], totals=totals)
    return farm, markets, req, plan


@pytest.mark.parametrize("kind,expected", [
    ("frost", 0), ("cold_wave", 0), ("dense_fog", 0), ("reduced_daylight", 0),
    ("labour_shortage", 0), ("vehicle_failure", 0), ("storage_failure", 60),
    ("market_price_decline", 0),
])
def test_crisis(kind, expected):
    farm, markets, req, plan = setup()
    event = Disruption(kind=kind, day=D, severity_pct=100)
    result = replan(plan, farm, markets, req, Actuals(), event, tariff=FREE)
    assert result.baseline.net_paise == expected
    assert result.revised.status == "optimal"
    assert result.loss_avoided_paise == result.revised.net_paise - expected
    if kind == "storage_failure":
        assert result.revised.future[0].storage_used_kg == 0
    if kind == "vehicle_failure":
        assert result.unmet == [(plan.allocations[0], 5)]
        assert result.revised.future[0].storage_used_kg == 3
    if kind == "market_price_decline":
        assert result.unmet == []


def test_opening_inventory_and_completed_activity():
    farm, markets, req, plan = setup()
    yesterday = D - timedelta(days=1)
    row = Day(yesterday, {"potato": 5}, {"potato": 2}, {"potato": 3},
              {"m0": {"potato": 2}}, {"m0": 1})
    actual = Actuals([row], {("potato", yesterday): 3}, 9, 24)
    plan.allocations[0].harvest_day = yesterday
    plan.allocations[0].quantity_kg = 3
    actual.remaining_standing_kg = {"potato": 0}
    result = replan(plan, farm, markets, req, actual, Disruption(kind="frost", day=D, severity_pct=100), tariff=FREE)
    assert result.completed == [row]
    assert result.baseline.net_paise == 24 - 9 + 3 * 12
    assert result.revised.net_paise == 24 - 9 + 3 * 20 - 3 * 2
    assert all(sum(r.harvested_kg.values()) == 0 for r in result.revised.future)


def test_fully_infeasible_crisis():
    farm, markets, req, plan = setup()
    actual = Actuals(opening_batches={("potato", D - timedelta(days=1)): 4})
    result = replan(plan, farm, markets, req, actual,
                    Disruption(kind="vehicle_failure", day=D, severity_pct=100), tariff=FREE)
    assert result.baseline.status == result.revised.status == "infeasible"
    assert result.loss_avoided_paise is None


def test_future_truck_outage_can_reschedule_using_shared_market_assumptions():
    from ..api.optimizer_adapter import OptimizerService
    from ..models.v1 import ReplanRequest

    farm, markets, req, plan = setup()
    event_day = D + timedelta(days=1)
    recovery_day = D + timedelta(days=2)
    farm.crops[0].window_end = recovery_day
    market = markets.markets[0]
    market.source = "live"
    market.quotes = [market.quotes[0].model_copy(update={"price_paise_per_kg": 1000})]
    plan.allocations[0].harvest_day = event_day
    plan.allocations[0].sale_day = event_day
    req = ReplanRequest(farm_id=farm.id, as_of=req.as_of, through=recovery_day, plan_id=plan.id,
                        event={"kind": "truck_loss", "day": event_day, "unavailable_pct": 100,
                               "affected_crop_ids": []})
    result = OptimizerService().replan(req, farm, markets, plan)
    assert result.baseline_net_paise == 0
    assert result.plan.totals.net_paise > 0
    assert result.loss_avoided_paise == result.plan.totals.net_paise
    assert all(a.sale_day != event_day for a in result.plan.allocations)
    assert any("planning assumptions" in warning or "as assumptions" in warning for warning in result.warnings)
    assert [q.day for q in market.quotes] == [D]
