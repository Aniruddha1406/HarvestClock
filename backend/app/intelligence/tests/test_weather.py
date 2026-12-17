"""Unit tests for HarvestClock weather intelligence, winter scenarios, and fallbacks."""
from __future__ import annotations

import unittest
from datetime import date

from backend.app.intelligence.weather import (
    ColdWaveThresholds,
    DenseFogThresholds,
    FrostThresholds,
    OpenMeteoConfig,
    ReducedDaylightThresholds,
    WeatherProviderError,
    WeatherService,
    WinterScenarioConfig,
)
from backend.app.models import v1


def _sample_open_meteo_payload() -> dict:
    return {
        "latitude": 22.9,
        "longitude": 88.39,
        "timezone": "Asia/Kolkata",
        "daily": {
            "time": ["2026-12-19", "2026-12-20", "2026-12-21"],
            "temperature_2m_min": [3.5, 5.2, 11.0],
            "temperature_2m_max": [14.0, 15.0, 23.0],
            "precipitation_sum": [0.0, 0.5, 4.2],
            "precipitation_probability_max": [10, 25, 80],
            "wind_speed_10m_max": [5.5, 11.0, 18.0],
            "wind_gusts_10m_max": [12.0, 18.5, 29.0],
            "sunshine_duration": [10800.0, 14400.0, 25200.0],  # 3h, 4h, 7h
            "daylight_duration": [37440.0, 37440.0, 37800.0],  # 10.4h, 10.4h, 10.5h
            "weather_code": [45, 3, 61],
        },
    }


class TestWeatherIntelligence(unittest.TestCase):
    def test_weather_live_normalization_and_winter_scenarios(self) -> None:
        calls: list[tuple[str, dict, float]] = []

        def fake_get(url: str, params: dict, timeout: float) -> tuple[int, dict]:
            calls.append((url, dict(params), timeout))
            return 200, _sample_open_meteo_payload()

        service = WeatherService(
            OpenMeteoConfig(timeout_seconds=3.5, max_retries=1, retry_backoff_seconds=0.0, cache_ttl_seconds=600),
            WinterScenarioConfig(
                frost=FrostThresholds(advisory_min_temp_c=4.0),
                cold_wave=ColdWaveThresholds(min_temp_c=6.0, max_temp_c=16.0, consecutive_days=2),
                dense_fog=DenseFogThresholds(wmo_fog_codes=[45, 48]),
                reduced_daylight=ReducedDaylightThresholds(min_sunshine_hours=4.5, min_daylight_hours=10.5),
            ),
            http_get=fake_get,
            sleep=lambda _: None,
        )

        report = service.get_weather(
            farm_id="wb-01",
            latitude=22.9,
            longitude=88.39,
            as_of=date(2026, 12, 19),
        )

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][2], 3.5)
        self.assertEqual(report.provenance.source, "live")
        self.assertEqual(report.provenance.provider, "open-meteo")
        self.assertFalse(report.provenance.is_fallback)
        self.assertTrue(report.provenance.is_forecast)

        # Shared v1 contract validation
        validated = v1.WeatherForecast.model_validate(report.forecast.model_dump())
        self.assertEqual(len(validated.days), 3)
        self.assertEqual(validated.days[0].min_temp_c, 3.5)
        self.assertEqual(validated.days[2].rain_mm, 4.2)

        # Extended metrics preserved
        self.assertEqual(report.days[0].max_temp_c, 14.0)
        self.assertEqual(report.days[2].precipitation_probability_pct, 80)
        self.assertEqual(report.days[2].wind_speed_max_kmh, 18.0)
        self.assertEqual(report.days[0].sunshine_duration_hours, 3.0)

        # All four winter scenarios detected and marked as unvalidated demo assumptions
        scenarios = {s.scenario for s in report.winter_signals}
        self.assertEqual(scenarios, {"frost", "cold_wave", "dense_fog", "reduced_daylight"})
        self.assertTrue(all(s.is_unvalidated_demo_assumption for s in report.winter_signals))

    def test_weather_retries_on_transient_failure_then_succeeds(self) -> None:
        attempts = 0

        def flaky_get(_url: str, _params: dict, _timeout: float) -> tuple[int, dict]:
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                return 503, {"error": "temporary outage"}
            return 200, _sample_open_meteo_payload()

        service = WeatherService(
            OpenMeteoConfig(max_retries=2, retry_backoff_seconds=0.0),
            http_get=flaky_get,
            sleep=lambda _: None,
        )
        report = service.get_weather(
            farm_id="wb-01",
            latitude=22.9,
            longitude=88.39,
            as_of=date(2026, 12, 19),
        )
        self.assertEqual(attempts, 3)
        self.assertEqual(report.provenance.source, "live")

    def test_weather_api_failure_falls_back_to_demo_fixture(self) -> None:
        attempts = 0

        def failing_get(_url: str, _params: dict, _timeout: float) -> tuple[int, dict]:
            nonlocal attempts
            attempts += 1
            raise WeatherProviderError("Connection timed out", retryable=True)

        service = WeatherService(
            OpenMeteoConfig(max_retries=2, retry_backoff_seconds=0.0),
            http_get=failing_get,
            sleep=lambda _: None,
        )
        report = service.get_weather(
            farm_id="wb-01",
            latitude=22.9,
            longitude=88.39,
            as_of=date(2026, 12, 19),
        )
        self.assertEqual(attempts, 3)
        self.assertEqual(report.provenance.source, "demo")
        self.assertEqual(report.provenance.provider, "demo-fixture")
        self.assertTrue(report.provenance.is_fallback)
        self.assertIn("timed out", report.provenance.error or "")
        self.assertEqual(len(report.forecast.days), 12)
        v1.WeatherForecast.model_validate(report.forecast.model_dump())

    def test_weather_missing_data_and_invalid_responses_trigger_fallback(self) -> None:
        invalid_payloads = [
            "not-a-dict",
            {"daily": {}},
            {"daily": {"time": ["2026-12-19"], "temperature_2m_min": [None]}},
            {"daily": {"time": ["2026-12-19", "2026-12-20"], "temperature_2m_min": [10.0]}},
            {"daily": {"time": ["bad-date"], "temperature_2m_min": [10.0]}},
            {"daily": {"time": ["2026-12-19"], "temperature_2m_min": ["cold"]}},
            {"daily": {"time": ["2026-12-19"], "temperature_2m_min": [10.0], "precipitation_sum": [-2.0]}},
        ]
        for payload in invalid_payloads:
            service = WeatherService(
                OpenMeteoConfig(max_retries=0),
                http_get=lambda _u, _p, _t, body=payload: (200, body),
            )
            report = service.get_weather(
                farm_id="wb-01",
                latitude=22.9,
                longitude=88.39,
                as_of=date(2026, 12, 19),
            )
            self.assertTrue(report.provenance.is_fallback, msg=f"Expected fallback for {payload!r}")
            self.assertEqual(report.provenance.source, "demo")
            self.assertIsNotNone(report.provenance.error)

    def test_weather_cached_data_hit_and_stale_cache_fallback(self) -> None:
        now = [100.0]
        should_fail = [False]
        calls = 0

        def controlled_get(_url: str, _params: dict, _timeout: float) -> tuple[int, dict]:
            nonlocal calls
            calls += 1
            if should_fail[0]:
                raise WeatherProviderError("Upstream 502", retryable=True)
            return 200, _sample_open_meteo_payload()

        service = WeatherService(
            OpenMeteoConfig(cache_ttl_seconds=60, max_retries=0, allow_stale_cache_fallback=True),
            http_get=controlled_get,
            clock=lambda: now[0],
        )

        # 1. Initial live call populates cache
        first = service.get_weather(farm_id="wb-01", latitude=22.9, longitude=88.39, as_of=date(2026, 12, 19))
        self.assertEqual(calls, 1)
        self.assertFalse(first.provenance.cache_hit)

        # 2. Within TTL -> fresh cache hit without calling provider
        now[0] = 120.0
        second = service.get_weather(farm_id="wb-01", latitude=22.9, longitude=88.39, as_of=date(2026, 12, 19))
        self.assertEqual(calls, 1)
        self.assertTrue(second.provenance.cache_hit)
        self.assertFalse(second.provenance.is_stale)
        self.assertFalse(second.provenance.is_fallback)

        # 3. Past TTL and upstream fails -> stale cache fallback preserves live data with stale warning
        now[0] = 200.0
        should_fail[0] = True
        third = service.get_weather(farm_id="wb-01", latitude=22.9, longitude=88.39, as_of=date(2026, 12, 19))
        self.assertEqual(calls, 2)
        self.assertEqual(third.provenance.source, "live")
        self.assertEqual(third.provenance.provider, "open-meteo-cache")
        self.assertTrue(third.provenance.cache_hit)
        self.assertTrue(third.provenance.is_stale)
        self.assertTrue(third.provenance.is_fallback)
        self.assertEqual(third.provenance.freshness, "stale")


if __name__ == "__main__":
    unittest.main()
