"""Unit tests for HarvestClock market providers, AGMARKNET parsing, and fallbacks."""
from __future__ import annotations

import unittest
from datetime import date

from backend.app.intelligence.market import (
    AgmarknetConfig,
    AgmarknetMarketProvider,
    FixtureMarketProvider,
    MarketDataError,
)
from backend.app.models import v1


def _sample_agmarknet_payload(arrival_date: str = "19/12/2026") -> dict:
    return {
        "records": [
            {
                "state": "West Bengal",
                "district": "Hooghly",
                "market": "Sheoraphuli",
                "commodity": "Potato",
                "arrival_date": arrival_date,
                "min_price": "1700",
                "max_price": "1900",
                "modal_price": "1850",
            },
            {
                "state": "West Bengal",
                "district": "Howrah",
                "market": "Ramrajatala",
                "commodity": "Tomato",
                "arrival_date": arrival_date,
                "min_price": "2600",
                "max_price": "3000",
                "modal_price": "2800",
            },
        ]
    }


class TestMarketIntelligence(unittest.TestCase):
    def test_markets_fixture_provider_three_demo_markets(self) -> None:
        provider = FixtureMarketProvider()
        report = provider.get_markets(
            farm_id="wb-01",
            as_of=date(2026, 12, 19),
            crop_ids=["potato", "strawberry", "cauliflower", "green-peas", "carrot", "tomato"],
        )

        self.assertEqual(report.provenance.source, "demo")
        self.assertEqual(report.provenance.provider, "demo-fixture")
        self.assertFalse(report.provenance.is_fallback)
        self.assertFalse(report.provenance.is_forecast)
        self.assertEqual(len(report.enriched_markets), 3)
        self.assertEqual(report.missing_crop_ids, [])

        # Check required metadata fields
        for mkt in report.enriched_markets:
            self.assertTrue(mkt.location.district)
            self.assertGreater(mkt.transport_cost_paise_per_kg, 0)
            self.assertEqual(mkt.freshness, "demo")
            self.assertTrue(all(q.is_forecast is False for q in mkt.quotes))
            self.assertTrue(all(q.demand_is_assumed for q in mkt.quotes))

        # Strict shared v1 contract validation
        v1.Markets.model_validate(report.markets.model_dump())

    def test_markets_missing_credentials_never_invents_live_prices(self) -> None:
        called = False

        def unexpected_get(_u: str, _p: dict, _t: float) -> tuple[int, dict]:
            nonlocal called
            called = True
            return 200, {}

        provider = AgmarknetMarketProvider(
            AgmarknetConfig(api_key=None),
            http_get=unexpected_get,
        )
        report = provider.get_markets(
            farm_id="wb-01",
            as_of=date(2026, 12, 19),
            state="West Bengal",
            crop_ids=["potato", "tomato"],
        )
        self.assertFalse(called)
        self.assertTrue(report.provenance.is_fallback)
        self.assertEqual(report.provenance.source, "demo")
        self.assertIn("credentials", (report.provenance.error or "").lower())

    def test_markets_agmarknet_live_normalization_and_missing_crop_reporting(self) -> None:
        provider = AgmarknetMarketProvider(
            AgmarknetConfig(api_key="test-key-placeholder", max_retries=0),
            http_get=lambda _u, _p, _t: (200, _sample_agmarknet_payload("19/12/2026")),
        )
        report = provider.get_markets(
            farm_id="wb-01",
            as_of=date(2026, 12, 19),
            state="West Bengal",
            crop_ids=["potato", "tomato", "strawberry"],
        )

        self.assertEqual(report.provenance.source, "live")
        self.assertEqual(report.provenance.provider, "agmarknet")
        self.assertTrue(report.provenance.is_historical_observation)
        self.assertFalse(report.provenance.is_forecast)
        self.assertEqual(report.provenance.freshness, "fresh")
        # Strawberry had no record in AGMARKNET -> reported missing, never invented!
        self.assertEqual(report.missing_crop_ids, ["strawberry"])

        # 1850 INR/quintal == 1850 paise/kg (18.50 INR/kg)
        potato_quote = next(
            q for m in report.enriched_markets for q in m.quotes if q.crop_id == "potato"
        )
        self.assertEqual(potato_quote.price_paise_per_kg, 1850)
        self.assertEqual(potato_quote.price_inr_per_kg, 18.5)
        self.assertEqual(potato_quote.observation_date, date(2026, 12, 19))
        self.assertFalse(potato_quote.is_forecast)
        v1.Markets.model_validate(report.markets.model_dump())

    def test_markets_stale_observation_detection(self) -> None:
        provider = AgmarknetMarketProvider(
            AgmarknetConfig(api_key="test-key-placeholder", stale_after_days=2, max_retries=0),
            http_get=lambda _u, _p, _t: (200, _sample_agmarknet_payload("10/12/2026")),
        )
        report = provider.get_markets(
            farm_id="wb-01",
            as_of=date(2026, 12, 19),
            crop_ids=["potato"],
        )
        self.assertEqual(report.provenance.source, "live")
        self.assertTrue(report.provenance.is_stale)
        self.assertEqual(report.provenance.freshness, "stale")

    def test_markets_api_failure_missing_and_invalid_responses_fallback(self) -> None:
        bad_responses = [
            (500, {"error": "server error"}),
            (200, "not-json-object"),
            (200, {}),
            (200, {"records": []}),
            (200, {"records": [{"commodity": "Potato", "market": "M1", "arrival_date": "bad", "modal_price": "1800"}]}),
            (200, {"records": [{"commodity": "Potato", "market": "M1", "arrival_date": "19/12/2026", "modal_price": "-5"}]}),
        ]
        for status, payload in bad_responses:
            provider = AgmarknetMarketProvider(
                AgmarknetConfig(api_key="test-key-placeholder", max_retries=0),
                http_get=lambda _u, _p, _t, s=status, p=payload: (s, p),
            )
            report = provider.get_markets(
                farm_id="wb-01",
                as_of=date(2026, 12, 19),
                crop_ids=["potato"],
            )
            self.assertTrue(report.provenance.is_fallback, msg=f"Expected fallback for {(status, payload)!r}")
            self.assertEqual(report.provenance.source, "demo")
            self.assertEqual(report.provenance.provider, "demo-fixture")

    def test_markets_cached_data_fallback_on_outage(self) -> None:
        now = [10.0]
        fail = [False]
        calls = 0

        def controlled_get(_u: str, _p: dict, _t: float) -> tuple[int, dict]:
            nonlocal calls
            calls += 1
            if fail[0]:
                raise MarketDataError("data.gov.in unreachable", retryable=True)
            return 200, _sample_agmarknet_payload("19/12/2026")

        provider = AgmarknetMarketProvider(
            AgmarknetConfig(api_key="test-key-placeholder", cache_ttl_seconds=30, max_retries=0),
            http_get=controlled_get,
            clock=lambda: now[0],
        )

        # First live fetch
        first = provider.get_markets(farm_id="wb-01", as_of=date(2026, 12, 19), crop_ids=["potato"])
        self.assertEqual(calls, 1)
        self.assertEqual(first.provenance.source, "live")

        # Fresh cache hit
        now[0] = 20.0
        second = provider.get_markets(farm_id="wb-01", as_of=date(2026, 12, 19), crop_ids=["potato"])
        self.assertEqual(calls, 1)
        self.assertTrue(second.provenance.cache_hit)
        self.assertFalse(second.provenance.is_fallback)

        # Expired TTL + upstream failure -> stale cache fallback
        now[0] = 100.0
        fail[0] = True
        third = provider.get_markets(farm_id="wb-01", as_of=date(2026, 12, 19), crop_ids=["potato"])
        self.assertEqual(calls, 2)
        self.assertEqual(third.provenance.source, "live")
        self.assertEqual(third.provenance.provider, "agmarknet-cache")
        self.assertTrue(third.provenance.is_fallback)
        self.assertTrue(third.provenance.is_stale)
        self.assertEqual(third.provenance.freshness, "stale")


if __name__ == "__main__":
    unittest.main()
