"""Open-Meteo weather integration, winter scenario assessment, caching, and deterministic fallback."""
from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from pydantic import BaseModel, ConfigDict, Field

from ..models import v1
from .state import DataProvenance, now_ist

try:
    import httpx
except ImportError:  # pragma: no cover - optional fallback when httpx is absent
    httpx = None  # type: ignore[assignment]


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_WEATHER_FIXTURE_PATH = REPO_ROOT / "contracts" / "fixtures" / "get_weather.response.json"
DEMO_REFERENCE_AS_OF = date(2026, 12, 19)

UNVALIDATED_DEMO_DISCLOSURE = (
    "Unvalidated demonstration threshold and crop-loss assumption; calibrate against local agronomy advisories."
)

HttpGetter = Callable[[str, Mapping[str, Any], float], tuple[int, Any]]


class WeatherProviderError(RuntimeError):
    """Raised when a weather provider fails, times out, or returns invalid data."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class FrostThresholds(BaseModel):
    """Configurable frost risk parameters (unvalidated demo assumptions)."""

    model_config = ConfigDict(extra="forbid")

    advisory_min_temp_c: float = 4.0
    severe_min_temp_c: float = 2.0
    frost_risk_alert_pct: int = Field(default=40, ge=0, le=100)
    assumed_crop_loss_pct: int = Field(default=25, ge=0, le=100)
    sensitive_crop_ids: list[str] = Field(default_factory=lambda: ["tomato", "strawberry", "green-peas"])
    is_validated: bool = False
    note: str = UNVALIDATED_DEMO_DISCLOSURE


class ColdWaveThresholds(BaseModel):
    """Configurable cold wave parameters (unvalidated demo assumptions)."""

    model_config = ConfigDict(extra="forbid")

    min_temp_c: float = 6.0
    max_temp_c: float = 16.0
    consecutive_days: int = Field(default=2, ge=1, le=14)
    assumed_crop_loss_pct: int = Field(default=15, ge=0, le=100)
    assumed_worker_efficiency_loss_pct: int = Field(default=15, ge=0, le=100)
    is_validated: bool = False
    note: str = UNVALIDATED_DEMO_DISCLOSURE


class DenseFogThresholds(BaseModel):
    """Configurable dense fog parameters (unvalidated demo assumptions)."""

    model_config = ConfigDict(extra="forbid")

    wmo_fog_codes: list[int] = Field(default_factory=lambda: [45, 48])
    visibility_threshold_m: float = Field(default=200.0, ge=0)
    max_wind_kmh: float = Field(default=8.0, ge=0)
    assumed_truck_delay_pct: int = Field(default=20, ge=0, le=100)
    assumed_harvest_delay_pct: int = Field(default=10, ge=0, le=100)
    is_validated: bool = False
    note: str = UNVALIDATED_DEMO_DISCLOSURE


class ReducedDaylightThresholds(BaseModel):
    """Configurable reduced winter daylight parameters (unvalidated demo assumptions)."""

    model_config = ConfigDict(extra="forbid")

    min_sunshine_hours: float = Field(default=4.5, ge=0, le=24)
    min_daylight_hours: float = Field(default=10.5, ge=0, le=24)
    assumed_worker_capacity_loss_pct: int = Field(default=15, ge=0, le=100)
    assumed_ripening_delay_days: int = Field(default=1, ge=0, le=14)
    is_validated: bool = False
    note: str = UNVALIDATED_DEMO_DISCLOSURE


class WinterScenarioConfig(BaseModel):
    """Bundled winter hazard thresholds explicitly tagged as unvalidated demo parameters."""

    model_config = ConfigDict(extra="forbid")

    frost: FrostThresholds = Field(default_factory=FrostThresholds)
    cold_wave: ColdWaveThresholds = Field(default_factory=ColdWaveThresholds)
    dense_fog: DenseFogThresholds = Field(default_factory=DenseFogThresholds)
    reduced_daylight: ReducedDaylightThresholds = Field(default_factory=ReducedDaylightThresholds)
    disclaimer: str = (
        "Winter scenario thresholds and loss percentages are unvalidated demonstration assumptions "
        "unless backed by local agronomic validation."
    )


class WinterScenarioSignal(BaseModel):
    """Detected winter scenario hazard for a specific forecast day."""

    model_config = ConfigDict(extra="forbid")

    scenario: Literal["frost", "cold_wave", "dense_fog", "reduced_daylight"]
    day: date
    severity: Literal["low", "moderate", "high"]
    trigger_metric: str
    observed_value: float | int | str
    threshold_value: float | int | str
    assumed_crop_loss_pct: int = Field(default=0, ge=0, le=100)
    assumed_worker_loss_pct: int = Field(default=0, ge=0, le=100)
    assumed_truck_loss_pct: int = Field(default=0, ge=0, le=100)
    is_unvalidated_demo_assumption: bool = True
    disclosure: str = UNVALIDATED_DEMO_DISCLOSURE


class EnrichedWeatherDay(BaseModel):
    """Extended daily weather forecast including winter indicators and shared-schema conversion."""

    model_config = ConfigDict(extra="forbid")

    day: date
    min_temp_c: float
    max_temp_c: float | None = None
    rain_mm: float = Field(ge=0)
    precipitation_probability_pct: int | None = Field(default=None, ge=0, le=100)
    wind_speed_max_kmh: float | None = Field(default=None, ge=0)
    wind_gusts_max_kmh: float | None = Field(default=None, ge=0)
    sunshine_duration_hours: float | None = Field(default=None, ge=0)
    daylight_duration_hours: float | None = Field(default=None, ge=0)
    visibility_min_m: float | None = Field(default=None, ge=0)
    weather_code: int | None = None
    frost_risk_pct: int = Field(ge=0, le=100)
    winter_signals: list[WinterScenarioSignal] = Field(default_factory=list)

    def to_v1_weather_day(self) -> v1.WeatherDay:
        """Normalize into the strict shared v1.WeatherDay wire contract."""
        return v1.WeatherDay(
            day=self.day,
            min_temp_c=self.min_temp_c,
            rain_mm=self.rain_mm,
            frost_risk_pct=self.frost_risk_pct,
        )


class WeatherReport(BaseModel):
    """Complete weather intelligence payload with normalized v1 forecast and provenance."""

    model_config = ConfigDict(extra="forbid")

    farm_id: str
    latitude: float
    longitude: float
    timezone: str
    as_of: date
    forecast: v1.WeatherForecast
    days: list[EnrichedWeatherDay]
    winter_signals: list[WinterScenarioSignal] = Field(default_factory=list)
    winter_config: WinterScenarioConfig = Field(default_factory=WinterScenarioConfig)
    provenance: DataProvenance


class OpenMeteoConfig(BaseModel):
    """Configuration for Open-Meteo API calls, retries, timeouts, and TTL caching."""

    model_config = ConfigDict(extra="forbid")

    base_url: str = "https://api.open-meteo.com/v1/forecast"
    timeout_seconds: float = Field(default=5.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_backoff_seconds: float = Field(default=0.2, ge=0)
    cache_ttl_seconds: int = Field(default=1800, ge=0)
    forecast_days: int = Field(default=12, ge=1, le=16)
    allow_stale_cache_fallback: bool = True


def _default_http_get(url: str, params: Mapping[str, Any], timeout_seconds: float) -> tuple[int, Any]:
    """Perform an HTTP GET returning (status_code, parsed_json_or_text)."""
    if httpx is not None:
        try:
            with httpx.Client(timeout=timeout_seconds, headers={"User-Agent": "Mozilla/5.0"}) as client:
                response = client.get(url, params=params)
                try:
                    payload = response.json()
                except ValueError:
                    payload = response.text
                return response.status_code, payload
        except httpx.TimeoutException as exc:
            raise WeatherProviderError(f"Open-Meteo request timed out: {exc}", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise WeatherProviderError(f"Open-Meteo transport failure: {exc}", retryable=True) from exc

    query = urlencode({k: str(v) for k, v in params.items()})
    full_url = f"{url}?{query}" if query else url
    try:
        with urlopen(full_url, timeout=timeout_seconds) as resp:  # noqa: S310 - HTTPS Open-Meteo URL
            raw = resp.read().decode("utf-8")
            try:
                return resp.status, json.loads(raw)
            except ValueError:
                return resp.status, raw
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body
    except (URLError, TimeoutError, OSError) as exc:
        raise WeatherProviderError(f"Open-Meteo transport failure: {exc}", retryable=True) from exc


def estimate_frost_risk_pct(
    min_temp_c: float,
    *,
    wind_speed_max_kmh: float | None = None,
    weather_code: int | None = None,
    thresholds: FrostThresholds | None = None,
) -> int:
    """Derive a deterministic 0..100 frost risk index when provider omits explicit frost risk."""
    cfg = thresholds or FrostThresholds()
    if min_temp_c <= cfg.severe_min_temp_c:
        base = 85
    elif min_temp_c <= cfg.advisory_min_temp_c:
        span = max(cfg.advisory_min_temp_c - cfg.severe_min_temp_c, 0.5)
        ratio = (cfg.advisory_min_temp_c - min_temp_c) / span
        base = int(round(45 + ratio * 35))
    elif min_temp_c <= 8.0:
        base = int(round(max(10.0, 40.0 - (min_temp_c - cfg.advisory_min_temp_c) * 7.5)))
    else:
        base = 5

    # Calm clear nights increase radiational frost risk slightly; high winds mix air and reduce it.
    if wind_speed_max_kmh is not None:
        if wind_speed_max_kmh <= 6.0 and min_temp_c <= 6.0:
            base += 5
        elif wind_speed_max_kmh >= 20.0:
            base -= 5

    if weather_code in (45, 48) and min_temp_c <= cfg.advisory_min_temp_c:
        base += 5

    return max(0, min(100, base))


def assess_winter_scenarios(
    days: Sequence[EnrichedWeatherDay],
    config: WinterScenarioConfig | None = None,
) -> list[WinterScenarioSignal]:
    """Evaluate daily weather observations against configurable winter hazard thresholds."""
    cfg = config or WinterScenarioConfig()
    all_signals: list[WinterScenarioSignal] = []

    cold_streak: list[EnrichedWeatherDay] = []
    for day_obs in days:
        day_obs.winter_signals.clear()

        # 1. Frost
        if (
            day_obs.min_temp_c <= cfg.frost.advisory_min_temp_c
            or day_obs.frost_risk_pct >= cfg.frost.frost_risk_alert_pct
        ):
            severity: Literal["low", "moderate", "high"] = (
                "high" if day_obs.min_temp_c <= cfg.frost.severe_min_temp_c or day_obs.frost_risk_pct >= 75 else "moderate"
            )
            sig = WinterScenarioSignal(
                scenario="frost",
                day=day_obs.day,
                severity=severity,
                trigger_metric="min_temp_c / frost_risk_pct",
                observed_value=f"{day_obs.min_temp_c:.1f}C / {day_obs.frost_risk_pct}%",
                threshold_value=f"<= {cfg.frost.advisory_min_temp_c:.1f}C or >= {cfg.frost.frost_risk_alert_pct}%",
                assumed_crop_loss_pct=cfg.frost.assumed_crop_loss_pct,
                disclosure=cfg.frost.note,
            )
            day_obs.winter_signals.append(sig)
            all_signals.append(sig)

        # 2. Cold wave tracking (low min_temp AND/OR suppressed max_temp)
        is_cold_day = day_obs.min_temp_c <= cfg.cold_wave.min_temp_c and (
            day_obs.max_temp_c is None or day_obs.max_temp_c <= cfg.cold_wave.max_temp_c
        )
        if is_cold_day:
            cold_streak.append(day_obs)
        else:
            cold_streak.clear()

        if len(cold_streak) >= cfg.cold_wave.consecutive_days:
            sig = WinterScenarioSignal(
                scenario="cold_wave",
                day=day_obs.day,
                severity="high" if day_obs.min_temp_c <= cfg.frost.advisory_min_temp_c else "moderate",
                trigger_metric=f"{len(cold_streak)}-day cold spell",
                observed_value=f"min {day_obs.min_temp_c:.1f}C"
                + (f", max {day_obs.max_temp_c:.1f}C" if day_obs.max_temp_c is not None else ""),
                threshold_value=(
                    f"min <= {cfg.cold_wave.min_temp_c:.1f}C for >= {cfg.cold_wave.consecutive_days} days"
                ),
                assumed_crop_loss_pct=cfg.cold_wave.assumed_crop_loss_pct,
                assumed_worker_loss_pct=cfg.cold_wave.assumed_worker_efficiency_loss_pct,
                disclosure=cfg.cold_wave.note,
            )
            day_obs.winter_signals.append(sig)
            all_signals.append(sig)

        # 3. Dense fog
        fog_by_code = day_obs.weather_code in cfg.dense_fog.wmo_fog_codes if day_obs.weather_code is not None else False
        fog_by_vis = (
            day_obs.visibility_min_m is not None
            and day_obs.visibility_min_m <= cfg.dense_fog.visibility_threshold_m
        )
        if fog_by_code or fog_by_vis:
            sig = WinterScenarioSignal(
                scenario="dense_fog",
                day=day_obs.day,
                severity="high" if fog_by_vis else "moderate",
                trigger_metric="weather_code / visibility_min_m",
                observed_value=(
                    f"WMO {day_obs.weather_code}"
                    if fog_by_code
                    else f"visibility {day_obs.visibility_min_m:.0f}m"
                ),
                threshold_value=f"WMO in {cfg.dense_fog.wmo_fog_codes} or visibility <= {cfg.dense_fog.visibility_threshold_m:.0f}m",
                assumed_truck_loss_pct=cfg.dense_fog.assumed_truck_delay_pct,
                assumed_worker_loss_pct=cfg.dense_fog.assumed_harvest_delay_pct,
                disclosure=cfg.dense_fog.note,
            )
            day_obs.winter_signals.append(sig)
            all_signals.append(sig)

        # 4. Reduced daylight
        low_sunshine = (
            day_obs.sunshine_duration_hours is not None
            and day_obs.sunshine_duration_hours < cfg.reduced_daylight.min_sunshine_hours
        )
        low_daylight = (
            day_obs.daylight_duration_hours is not None
            and day_obs.daylight_duration_hours < cfg.reduced_daylight.min_daylight_hours
        )
        if low_sunshine or low_daylight:
            observed_parts = []
            if day_obs.sunshine_duration_hours is not None:
                observed_parts.append(f"sunshine {day_obs.sunshine_duration_hours:.1f}h")
            if day_obs.daylight_duration_hours is not None:
                observed_parts.append(f"daylight {day_obs.daylight_duration_hours:.1f}h")
            sig = WinterScenarioSignal(
                scenario="reduced_daylight",
                day=day_obs.day,
                severity="moderate" if low_sunshine else "low",
                trigger_metric="sunshine_duration_hours / daylight_duration_hours",
                observed_value=", ".join(observed_parts),
                threshold_value=(
                    f"sunshine < {cfg.reduced_daylight.min_sunshine_hours:.1f}h "
                    f"or daylight < {cfg.reduced_daylight.min_daylight_hours:.1f}h"
                ),
                assumed_worker_loss_pct=cfg.reduced_daylight.assumed_worker_capacity_loss_pct,
                disclosure=cfg.reduced_daylight.note,
            )
            day_obs.winter_signals.append(sig)
            all_signals.append(sig)

    return all_signals


def _as_optional_float(seq: Any, idx: int, field_name: str, *, allow_negative: bool = True) -> float | None:
    if seq is None:
        return None
    if not isinstance(seq, list) or idx >= len(seq):
        raise WeatherProviderError(f"Open-Meteo field '{field_name}' has invalid shape or length.")
    val = seq[idx]
    if val is None:
        return None
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
        raise WeatherProviderError(f"Open-Meteo field '{field_name}' contains non-numeric value: {val!r}")
    num = float(val)
    if not allow_negative and num < 0:
        raise WeatherProviderError(f"Open-Meteo field '{field_name}' cannot be negative: {num}")
    return num


def _as_optional_int(seq: Any, idx: int, field_name: str, *, min_val: int | None = None, max_val: int | None = None) -> int | None:
    num = _as_optional_float(seq, idx, field_name, allow_negative=(min_val is None or min_val < 0))
    if num is None:
        return None
    rounded = int(round(num))
    if min_val is not None and rounded < min_val:
        raise WeatherProviderError(f"Open-Meteo field '{field_name}' below minimum {min_val}: {rounded}")
    if max_val is not None and rounded > max_val:
        raise WeatherProviderError(f"Open-Meteo field '{field_name}' above maximum {max_val}: {rounded}")
    return rounded


def parse_open_meteo_response(
    payload: Any,
    *,
    farm_id: str,
    latitude: float,
    longitude: float,
    timezone_name: str,
    as_of: date,
    winter_config: WinterScenarioConfig | None = None,
    fetched_at: datetime | None = None,
) -> WeatherReport:
    """Validate and normalize a raw Open-Meteo JSON response into WeatherReport + v1.WeatherForecast."""
    if not isinstance(payload, dict):
        raise WeatherProviderError("Open-Meteo response must be a JSON object.")

    daily = payload.get("daily")
    if not isinstance(daily, dict):
        raise WeatherProviderError("Open-Meteo response missing 'daily' object.")

    times = daily.get("time")
    min_temps = daily.get("temperature_2m_min")
    if not isinstance(times, list) or not times:
        raise WeatherProviderError("Open-Meteo response missing non-empty 'daily.time' array.")
    if not isinstance(min_temps, list) or len(min_temps) != len(times):
        raise WeatherProviderError("Open-Meteo 'daily.temperature_2m_min' missing or length mismatch.")

    max_temps = daily.get("temperature_2m_max")
    rain_sums = daily.get("precipitation_sum")
    precip_probs = daily.get("precipitation_probability_max")
    wind_speeds = daily.get("wind_speed_10m_max")
    wind_gusts = daily.get("wind_gusts_10m_max")
    sunshine_secs = daily.get("sunshine_duration")
    daylight_secs = daily.get("daylight_duration")
    weather_codes = daily.get("weather_code")
    visibility_mins = daily.get("visibility_min")

    cfg = winter_config or WinterScenarioConfig()
    warnings: list[str] = []
    days: list[EnrichedWeatherDay] = []

    for idx, raw_day in enumerate(times):
        if not isinstance(raw_day, str):
            raise WeatherProviderError(f"Invalid date entry in 'daily.time': {raw_day!r}")
        try:
            parsed_day = date.fromisoformat(raw_day)
        except ValueError as exc:
            raise WeatherProviderError(f"Unparseable ISO date in 'daily.time': {raw_day!r}") from exc

        min_temp = _as_optional_float(min_temps, idx, "temperature_2m_min")
        if min_temp is None:
            raise WeatherProviderError(f"Missing required temperature_2m_min for {parsed_day.isoformat()}.")

        max_temp = _as_optional_float(max_temps, idx, "temperature_2m_max")
        rain_mm = _as_optional_float(rain_sums, idx, "precipitation_sum", allow_negative=False)
        if rain_mm is None:
            rain_mm = 0.0
            if f"Missing precipitation_sum for {parsed_day.isoformat()}; defaulted to 0.0 mm." not in warnings:
                warnings.append("Open-Meteo omitted precipitation_sum for one or more days; defaulted to 0.0 mm.")

        precip_prob = _as_optional_int(precip_probs, idx, "precipitation_probability_max", min_val=0, max_val=100)
        wind_max = _as_optional_float(wind_speeds, idx, "wind_speed_10m_max", allow_negative=False)
        gust_max = _as_optional_float(wind_gusts, idx, "wind_gusts_10m_max", allow_negative=False)
        sun_sec = _as_optional_float(sunshine_secs, idx, "sunshine_duration", allow_negative=False)
        day_sec = _as_optional_float(daylight_secs, idx, "daylight_duration", allow_negative=False)
        vis_m = _as_optional_float(visibility_mins, idx, "visibility_min", allow_negative=False)
        wmo_code = _as_optional_int(weather_codes, idx, "weather_code", min_val=0, max_val=99)

        frost_pct = estimate_frost_risk_pct(
            min_temp,
            wind_speed_max_kmh=wind_max,
            weather_code=wmo_code,
            thresholds=cfg.frost,
        )

        days.append(
            EnrichedWeatherDay(
                day=parsed_day,
                min_temp_c=min_temp,
                max_temp_c=max_temp,
                rain_mm=rain_mm,
                precipitation_probability_pct=precip_prob,
                wind_speed_max_kmh=wind_max,
                wind_gusts_max_kmh=gust_max,
                sunshine_duration_hours=round(sun_sec / 3600.0, 2) if sun_sec is not None else None,
                daylight_duration_hours=round(day_sec / 3600.0, 2) if day_sec is not None else None,
                visibility_min_m=vis_m,
                weather_code=wmo_code,
                frost_risk_pct=frost_pct,
            )
        )

    signals = assess_winter_scenarios(days, cfg)
    if signals:
        warnings.append(cfg.disclaimer)

    v1_forecast = v1.WeatherForecast(
        farm_id=farm_id,
        as_of=as_of,
        source="live",
        days=[d.to_v1_weather_day() for d in days],
    )
    provenance = DataProvenance(
        source="live",
        provider="open-meteo",
        as_of=as_of,
        fetched_at=fetched_at or now_ist(),
        freshness="fresh",
        is_fallback=False,
        is_stale=False,
        cache_hit=False,
        is_forecast=True,
        is_unvalidated_demo_assumption=bool(signals),
        warnings=warnings,
    )
    return WeatherReport(
        farm_id=farm_id,
        latitude=latitude,
        longitude=longitude,
        timezone=timezone_name,
        as_of=as_of,
        forecast=v1_forecast,
        days=days,
        winter_signals=signals,
        winter_config=cfg,
        provenance=provenance,
    )


def load_demo_weather_report(
    *,
    farm_id: str,
    latitude: float,
    longitude: float,
    as_of: date,
    timezone_name: str = "Asia/Kolkata",
    fixture_path: Path | None = None,
    winter_config: WinterScenarioConfig | None = None,
    is_fallback: bool = False,
    error: str | None = None,
    extra_warnings: Sequence[str] = (),
) -> WeatherReport:
    """Load deterministic demonstration weather data with explicit demo provenance."""
    path = fixture_path or DEFAULT_WEATHER_FIXTURE_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))
    fixture_forecast = v1.WeatherForecast.model_validate(raw)

    cfg = winter_config or WinterScenarioConfig()
    shift_days = (as_of - fixture_forecast.as_of).days

    enriched_days: list[EnrichedWeatherDay] = []
    for item in fixture_forecast.days:
        day_shifted = item.day + timedelta(days=shift_days)
        # Synthesize deterministic winter indicators consistent with the Hooghly December fixture.
        max_temp = round(item.min_temp_c + 11.5, 1)
        precip_prob = 35 if item.rain_mm > 0 else 5
        wind_max = 11.0 if item.rain_mm > 0 else 7.5
        enriched_days.append(
            EnrichedWeatherDay(
                day=day_shifted,
                min_temp_c=item.min_temp_c,
                max_temp_c=max_temp,
                rain_mm=item.rain_mm,
                precipitation_probability_pct=precip_prob,
                wind_speed_max_kmh=wind_max,
                wind_gusts_max_kmh=round(wind_max + 6.0, 1),
                sunshine_duration_hours=6.5 if item.rain_mm == 0 else 4.2,
                daylight_duration_hours=10.7,
                weather_code=61 if item.rain_mm > 0 else 1,
                frost_risk_pct=item.frost_risk_pct,
            )
        )

    signals = assess_winter_scenarios(enriched_days, cfg)
    v1_forecast = v1.WeatherForecast(
        farm_id=farm_id,
        as_of=as_of,
        source="demo",
        days=[d.to_v1_weather_day() for d in enriched_days],
    )

    warnings = list(extra_warnings)
    if is_fallback:
        warnings.append(
            "External weather provider unavailable; using deterministic West Bengal demonstration fallback data."
        )
    else:
        warnings.append("Using synthetic demonstration weather fixture; not a live weather forecast.")
    if shift_days != 0:
        warnings.append(
            f"Demo weather dates shifted by {shift_days:+d} days from reference fixture date {fixture_forecast.as_of.isoformat()}."
        )

    provenance = DataProvenance(
        source="demo",
        provider="demo-fixture",
        as_of=as_of,
        fetched_at=now_ist(),
        freshness="demo",
        is_fallback=is_fallback,
        is_stale=False,
        cache_hit=False,
        is_forecast=False,
        is_unvalidated_demo_assumption=True,
        warnings=warnings,
        error=error,
    )
    return WeatherReport(
        farm_id=farm_id,
        latitude=latitude,
        longitude=longitude,
        timezone=timezone_name,
        as_of=as_of,
        forecast=v1_forecast,
        days=enriched_days,
        winter_signals=signals,
        winter_config=cfg,
        provenance=provenance,
    )


class WeatherService:
    """Open-Meteo client with TTL caching, limited retries, and deterministic fallback."""

    def __init__(
        self,
        config: OpenMeteoConfig | None = None,
        winter_config: WinterScenarioConfig | None = None,
        *,
        http_get: HttpGetter | None = None,
        fixture_path: Path | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.config = config or OpenMeteoConfig()
        self.winter_config = winter_config or WinterScenarioConfig()
        self._http_get = http_get or _default_http_get
        self._fixture_path = fixture_path or DEFAULT_WEATHER_FIXTURE_PATH
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._cache: dict[tuple[float, float, str, int, date], tuple[float, WeatherReport]] = {}

    def clear_cache(self) -> None:
        """Clear all cached weather responses."""
        self._cache.clear()

    def _cache_key(
        self,
        latitude: float,
        longitude: float,
        timezone_name: str,
        as_of: date,
    ) -> tuple[float, float, str, int, date]:
        return (round(latitude, 4), round(longitude, 4), timezone_name, self.config.forecast_days, as_of)

    def _fetch_open_meteo(
        self,
        *,
        farm_id: str,
        latitude: float,
        longitude: float,
        timezone_name: str,
        as_of: date,
    ) -> WeatherReport:
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone_name,
            "forecast_days": self.config.forecast_days,
            "daily": ",".join(
                [
                    "temperature_2m_min",
                    "temperature_2m_max",
                    "precipitation_sum",
                    "precipitation_probability_max",
                    "wind_speed_10m_max",
                    "wind_gusts_10m_max",
                    "sunshine_duration",
                    "daylight_duration",
                    "weather_code",
                ]
            ),
        }

        last_exc: Exception | None = None
        attempts = self.config.max_retries + 1
        for attempt in range(attempts):
            try:
                status_code, payload = self._http_get(self.config.base_url, params, self.config.timeout_seconds)
                if status_code == 200:
                    return parse_open_meteo_response(
                        payload,
                        farm_id=farm_id,
                        latitude=latitude,
                        longitude=longitude,
                        timezone_name=timezone_name,
                        as_of=as_of,
                        winter_config=self.winter_config,
                    )
                retryable = status_code >= 500 or status_code == 429
                last_exc = WeatherProviderError(
                    f"Open-Meteo returned HTTP {status_code}.",
                    retryable=retryable,
                )
                if not retryable:
                    raise last_exc
            except WeatherProviderError as exc:
                last_exc = exc
                if not exc.retryable:
                    raise
            except Exception as exc:  # noqa: BLE001 - normalize unexpected HTTP client exceptions
                last_exc = WeatherProviderError(f"Open-Meteo request failed: {exc}", retryable=True)

            if attempt + 1 < attempts and self.config.retry_backoff_seconds > 0:
                self._sleep(self.config.retry_backoff_seconds * (attempt + 1))

        raise last_exc or WeatherProviderError("Open-Meteo request failed.")

    def get_weather(
        self,
        *,
        farm_id: str,
        latitude: float,
        longitude: float,
        as_of: date,
        timezone_name: str = "Asia/Kolkata",
        use_live: bool = True,
        allow_fallback: bool = True,
    ) -> WeatherReport:
        """Retrieve normalized weather report using live Open-Meteo with cache and demo fallback."""
        if not use_live:
            return load_demo_weather_report(
                farm_id=farm_id,
                latitude=latitude,
                longitude=longitude,
                as_of=as_of,
                timezone_name=timezone_name,
                fixture_path=self._fixture_path,
                winter_config=self.winter_config,
                is_fallback=False,
            )

        key = self._cache_key(latitude, longitude, timezone_name, as_of)
        now_mono = self._clock()
        cached_entry = self._cache.get(key)
        if cached_entry is not None:
            expires_at, cached_report = cached_entry
            if now_mono < expires_at:
                report = cached_report.model_copy(deep=True)
                report.farm_id = farm_id
                report.forecast.farm_id = farm_id
                report.provenance.cache_hit = True
                report.provenance.is_stale = False
                report.provenance.is_fallback = False
                report.provenance.freshness = "fresh"
                return report

        try:
            live_report = self._fetch_open_meteo(
                farm_id=farm_id,
                latitude=latitude,
                longitude=longitude,
                timezone_name=timezone_name,
                as_of=as_of,
            )
            if self.config.cache_ttl_seconds > 0:
                self._cache[key] = (now_mono + self.config.cache_ttl_seconds, live_report.model_copy(deep=True))
            return live_report
        except Exception as exc:  # noqa: BLE001 - guarantee deterministic fallback on any provider error
            if not allow_fallback:
                if isinstance(exc, WeatherProviderError):
                    raise
                raise WeatherProviderError(f"Open-Meteo request failed: {exc}", retryable=True) from exc
            if cached_entry is not None and self.config.allow_stale_cache_fallback:
                _, stale_report = cached_entry
                report = stale_report.model_copy(deep=True)
                report.farm_id = farm_id
                report.forecast.farm_id = farm_id
                report.provenance.provider = "open-meteo-cache"
                report.provenance.cache_hit = True
                report.provenance.is_stale = True
                report.provenance.is_fallback = True
                report.provenance.freshness = "stale"
                report.provenance.error = str(exc)
                report.provenance.warnings.append(
                    f"Live Open-Meteo call failed ({exc}); serving stale cached weather forecast."
                )
                return report

            return load_demo_weather_report(
                farm_id=farm_id,
                latitude=latitude,
                longitude=longitude,
                as_of=as_of,
                timezone_name=timezone_name,
                fixture_path=self._fixture_path,
                winter_config=self.winter_config,
                is_fallback=True,
                error=str(exc),
            )
