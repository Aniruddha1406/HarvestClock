from datetime import timedelta

import pytest

from backend.app.models.v1 import SimulateRequest, Simulation
from backend.app.optimizer.simulator import simulate, SimulationAssumptions
from backend.app.optimizer.test_optimizer import D, free, tiny


def setup_farm():
    farm, markets, _ = tiny()
    later = D + timedelta(days=1)
    crop = farm.crops[0]
    crop.window_end = later
    crop.quantity_kg = crop.kg_per_worker_day = 2
    farm.crops.append(crop.model_copy(update={"id": "peas", "name": "Peas"}))
    market = markets.markets[0]
    market.quotes.extend([q.model_copy(update={"crop_id": "peas", "price_paise_per_kg": 100})
                          for q in list(market.quotes)])
    req = SimulateRequest(farm_id=farm.id, crop_id=crop.id, market_id=market.id,
                          as_of=D, compare_day=later)
    return farm, markets, req


def test_price_changes_the_preferred_full_farm_plan():
    farm, markets, req = setup_farm()
    for later_price, winner in [(5, "harvest_now"), (50, "wait")]:
        comparison = simulate(farm, markets, req, tariff=free(),
                              assumptions=SimulationAssumptions(prices_by_day={req.compare_day: later_price}))
        nets = {name: result.amounts_paise["net"] for name, result in comparison.items()}
        assert max(nets, key=nets.get) == winner
        dto = Simulation.model_validate(comparison.to_v1().model_dump())
        assert dto.wait.net_paise == nets["wait"]
    assert markets.markets[0].quotes[1].price_paise_per_kg == 20


def test_shared_labour_moves_other_crop_and_each_strategy_balances_inventory():
    farm, markets, req = setup_farm()
    comparison = simulate(farm, markets, req, tariff=free(), assumptions=SimulationAssumptions(workers=1))
    assert comparison["harvest_now"].schedule[1].harvested_kg["peas"] == 2
    assert comparison["wait"].schedule[0].harvested_kg["peas"] == 2
    assert comparison.other_crop_changes["wait"][0]["harvested_kg"] == 2
    assert comparison["store"].schedule[0].stored_kg["potato"] == 2
    for result in comparison.values():
        assert result.status == "optimal"
        for crop in farm.crops:
            stock = 0
            for day in result.schedule:
                stock += day.harvested_kg[crop.id] - day.weather_loss_kg[crop.id] - day.spoilage_kg[crop.id]
                stock -= sum(load.get(crop.id, 0) for load in day.sales_kg.values())
                assert stock == day.stored_kg[crop.id]
            assert stock == 0
    assert farm.resources.workers != 1


def test_storage_infeasible_is_explicit():
    farm, markets, req = setup_farm()
    farm.resources.storage.capacity_kg = 0
    comparison = simulate(farm, markets, req, tariff=free())
    assert comparison["store"].status == "infeasible"
    assert "0 kg capacity" in comparison["store"].conflicts[0]
    assert comparison["wait"].status == "optimal"
    response = comparison.to_v1()
    assert response.store.status == "infeasible"
    assert "0 kg capacity" in response.store.reason
    assert response.wait.status == "feasible"


@pytest.mark.parametrize("days", [0, -1])
def test_invalid_wait(days):
    farm, markets, req = setup_farm()
    with pytest.raises(ValueError, match="later comparison day"):
        simulate(farm, markets, req.model_copy(update={"compare_day": D + timedelta(days=days)}))
