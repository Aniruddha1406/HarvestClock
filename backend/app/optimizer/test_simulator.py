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

def test_explicit_price_projects_prior_demand_without_mutating_quotes():
    from backend.app.api.optimizer_adapter import OptimizerService
    farm, markets, req = setup_farm()
    market = markets.markets[0]
    market.quotes = [q for q in market.quotes if q.day == req.as_of]
    service = OptimizerService()
    assert service.simulate(req, farm, markets, tariff=free()).wait.status == "infeasible"
    scenario = req.model_copy(update={"expected_price_paise_per_kg": 50})
    result = service.simulate(scenario, farm, markets, tariff=free())
    assert result.wait.status == "feasible"
    assert any("demand carried" in note for note in result.explanation.assumptions)
    assert all(q.day == req.as_of for q in market.quotes)


def test_smaller_trial_lot_shares_labour_with_other_crops():
    farm, markets, req = setup_farm()
    farm.crops[0].quantity_kg = 20
    full = simulate(farm, markets, req, tariff=free())
    partial = simulate(farm, markets, req.model_copy(update={"scenario_quantity_kg": 2}), tariff=free())
    assert full["harvest_now"].status == "infeasible"
    assert partial["harvest_now"].status == "optimal"
    assert sum(row.harvested_kg["peas"] for row in partial["harvest_now"].schedule) > 0
    assert farm.crops[0].quantity_kg == 20


def test_zero_quotes_crop_uses_farmer_price_estimate_and_preserves_existing_quote():
    from fastapi import HTTPException
    from backend.app.api.optimizer_adapter import OptimizerService
    from backend.app.models.v1 import Crop

    farm, markets, req = setup_farm()
    strawberry = Crop(
        id="strawberry",
        name="Strawberry",
        quantity_kg=2,
        window_start=req.as_of,
        window_end=req.compare_day,
        kg_per_worker_day=2,
        source="live",
    )
    farm.crops.append(strawberry)
    straw_req = req.model_copy(update={"crop_id": "strawberry"})
    service = OptimizerService()

    # Neither quote nor expected price -> friendly 422 asking for expected price
    with pytest.raises(HTTPException) as exc_info:
        service.simulate(straw_req, farm, markets, tariff=free())
    assert exc_info.value.status_code == 422
    assert "expected mandi price" in exc_info.value.detail.lower()

    # With farmer-entered expected price -> all 3 strategies succeed & labeled as farmer-provided
    sim = service.simulate(
        straw_req.model_copy(update={"expected_price_paise_per_kg": 16000}),
        farm,
        markets,
        tariff=free(),
    )
    assert sim.harvest_now.status == "feasible"
    assert sim.wait.status == "feasible"
    assert sim.store.status == "feasible"
    assert any("farmer-provided price estimate" in note.lower() for note in sim.explanation.assumptions)

    # Partial missing quote: as_of has real quote (price 20), compare_day is missing.
    # Entering expected_price_paise_per_kg=50 must preserve real quote on as_of (20 * 2 = 40)
    # and use 50 only for compare_day (50 * 2 = 100).
    market = markets.markets[0]
    market.quotes = [q for q in market.quotes if not (q.crop_id == req.crop_id and q.day == req.compare_day)]
    partial = service.simulate(
        req.model_copy(update={"expected_price_paise_per_kg": 50}),
        farm,
        markets,
        tariff=free(),
    )
    assert partial.harvest_now.status == "feasible"
    assert partial.wait.status == "feasible"
    assert partial.store.status == "feasible"
    assert partial.wait.revenue_paise > partial.harvest_now.revenue_paise
    assert any(note.startswith(str(req.compare_day)) for note in partial.explanation.assumptions)
    assert not any(note.startswith(str(req.as_of)) for note in partial.explanation.assumptions)
