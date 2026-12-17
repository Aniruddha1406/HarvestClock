from datetime import date

import pytest
from pydantic import ValidationError

from backend.app.intelligence.market import (
    AgmarknetConfig,
    AgmarknetMarketProvider,
    MarketComparisonRequest,
    MarketTerms,
    parse_agmarknet_response,
)


@pytest.fixture
def report():
    def record(market, commodity, price, day="18/12/2026"):
        return {"market": market, "district": "Hooghly", "state": "West Bengal",
                "commodity": commodity, "modal_price": price, "arrival_date": day}

    return parse_agmarknet_response(
        {"records": [record("Near", "Potato", "1800"), record("Far", "Potato", "2000"),
                     record("Future", "Potato", "3000", "20/12/2026"),
                     record("Missing", "Tomato", "1800"), record("Near", "Potato", "NaN")]},
        farm_id="farm-1", as_of=date(2026, 12, 19), config=AgmarknetConfig(),
    )


def test_ranks_by_net_return_and_preserves_observations(report):
    before = report.model_dump()
    result = report.compare(MarketComparisonRequest(
        crop_id="potato", quantity_kg=100, remaining_truck_kg=100,
        market_terms={"hooghly-far": MarketTerms(transport_cost_paise_per_kg=400,
                                                 handling_cost_paise_per_kg=20, other_cost_paise=50)},
    ))
    near, far = result.options[:2]
    assert (near.rank, far.rank) == (1, 2)
    assert near.net_returns_paise == 165000
    assert far.price_paise_per_kg > near.price_paise_per_kg
    assert far.observation_date == date(2026, 12, 18)
    assert far.source == "live" and far.freshness == "fresh"
    assert far.revenue_paise == 200000
    assert (far.transport_cost_paise, far.handling_cost_paise, far.other_cost_paise) == (40000, 2000, 50)
    assert far.net_returns_paise == 157950
    overridden = report.compare(MarketComparisonRequest(
        crop_id="potato", quantity_kg=100, remaining_truck_kg=100,
        price_overrides_paise_per_kg={"hooghly-near": 0},
    ))
    assert overridden.options[0].market_id == "hooghly-far"
    near = overridden.options[1]
    assert near.price_overridden and near.price_paise_per_kg == 0
    assert near.observed_price_paise_per_kg == 1800
    assert report.model_dump() == before


def test_reports_unavailable_missing_prices_demand_and_transport(report):
    result = report.compare(MarketComparisonRequest(
        crop_id="potato", quantity_kg=1001, remaining_truck_kg=1000,
        market_terms={"hooghly-near": MarketTerms(available=False)},
    ))
    options = {option.name: option for option in result.options}
    assert "Market unavailable." in options["Near"].conflicts
    assert "Missing crop price." in options["Missing"].conflicts
    assert "Missing crop price." in options["Future"].conflicts
    assert "Insufficient market demand for the full lot." in options["Far"].conflicts
    assert "Insufficient or unavailable transportation for the full lot." in options["Far"].conflicts
    assert all(not option.feasible and option.rank is None and option.net_returns_paise is None
               for option in options.values())

    result = report.compare(MarketComparisonRequest(
        crop_id="potato", quantity_kg=100, remaining_truck_kg=100,
        market_terms={"hooghly-far": MarketTerms(transport_available=False)},
    ))
    assert result.options[0].market_id == "hooghly-near"
    far = next(option for option in result.options if option.market_id == "hooghly-far")
    assert far.conflicts == ["Insufficient or unavailable transportation for the full lot."]


def test_fixture_fallback_is_labelled_and_normalized_for_optimizer():
    report = AgmarknetMarketProvider(AgmarknetConfig(api_key=None)).get_markets(
        farm_id="wb-01", as_of=date(2026, 12, 19),
    )
    result = report.compare(MarketComparisonRequest(
        crop_id="potato", quantity_kg=100, remaining_truck_kg=100,
    ))
    assert result.provenance.is_fallback
    assert len(result.options) == 3
    assert all(option.source == option.freshness == "demo" for option in result.options)
    winner = result.options[0]
    optimizer_market = next(m for m in report.markets.markets if m.id == winner.market_id)
    quote = next(q for q in optimizer_market.quotes if q.crop_id == "potato" and q.day == result.as_of)
    assert quote.price_paise_per_kg == winner.observed_price_paise_per_kg
    assert quote.demand_kg == winner.demand_kg


@pytest.mark.parametrize("fields", [
    {"quantity_kg": 0}, {"quantity_kg": 1.5}, {"remaining_truck_kg": True},
    {"remaining_truck_kg": -1}, {"price_overrides_paise_per_kg": {"market": -1}},
    {"price_overrides_paise_per_kg": {"market": "100"}},
])
def test_validates_comparison_inputs(fields):
    with pytest.raises(ValidationError):
        MarketComparisonRequest.model_validate({
            "crop_id": "potato", "quantity_kg": 100, "remaining_truck_kg": 100, **fields,
        })
