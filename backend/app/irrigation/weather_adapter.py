"""Open-Meteo weather adapter for Smart Winter Irrigation (ET0, humidity, wind, radiation, rain)."""
from __future__ import annotations

import math
import time
from datetime import date, timedelta
from typing import Callable, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL_SECONDS = 900.0


class IrrigationWeatherDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date
    min_temp_c: float
    max_temp_c: float
    mean_humidity_pct: float = Field(ge=0, le=100)
    rain_mm: float = Field(ge=0)
    wind_speed_max_kmh: float = Field(ge=0)
    solar_radiation_mj_m2: float = Field(ge=0)
    et0_mm: float = Field(ge=0)
    et0_source: Literal["open_meteo_penman_monteith", "hargreaves_fallback", "sample_estimate"]


class IrrigationWeatherPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float
    longitude: float
    timezone: str
    source: Literal["live", "sample"]
    provider: str
    is_fallback: bool
    notice: str | None = None
    days: list[IrrigationWeatherDay]


def _hargreaves_et0(day: date, latitude: float, t_min: float, t_max: float) -> float:
    """Simplified Hargreaves-Samani ET0 fallback (mm/day) when Open-Meteo ET0 is absent."""
    doy = day.timetuple().tm_yday
    lat_rad = math.radians(latitude)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * doy / 365.0)
    delta = 0.409 * math.sin(2.0 * math.pi * doy / 365.0 - 1.39)
    ws_arg = max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta)))
    ws = math.acos(ws_arg)
    ra = (
        (24.0 * 60.0 / math.pi)
        * 0.0820
        * dr
        * (ws * math.sin(lat_rad) * math.sin(delta) + math.cos(lat_rad) * math.cos(delta) * math.sin(ws))
    )
    t_mean = (t_min + t_max) / 2.0
    t_diff = max(0.5, t_max - t_min)
    # 0.408 converts MJ/m^2/day to mm/day equivalent
    et0 = 0.0023 * (ra * 0.408) * (t_mean + 17.8) * math.sqrt(t_diff)
    return round(max(0.5, min(12.0, et0)), 2)


def _sample_winter_weather(latitude: float, longitude: float, timezone_name: str, start: date) -> IrrigationWeatherPayload:
    """Clearly-labeled fallback winter weather when Open-Meteo is unreachable."""
    pattern = [
        (7.5, 20.5, 68.0, 0.0, 8.0, 12.8, 2.3),
        (6.2, 19.2, 72.0, 0.0, 9.5, 11.9, 2.1),
        (8.0, 18.0, 82.0, 9.5, 12.0, 8.2, 1.5),
        (7.2, 18.8, 79.0, 3.0, 10.0, 10.4, 1.9),
        (4.5, 17.5, 74.0, 0.0, 7.0, 12.1, 2.0),
        (1.8, 16.2, 76.0, 0.0, 6.5, 12.4, 1.8),
        (5.5, 19.0, 70.0, 0.0, 8.5, 13.0, 2.2),
    ]
    days = [
        IrrigationWeatherDay(
            day=start + timedelta(days=i),
            min_temp_c=p[0],
            max_temp_c=p[1],
            mean_humidity_pct=p[2],
            rain_mm=p[3],
            wind_speed_max_kmh=p[4],
            solar_radiation_mj_m2=p[5],
            et0_mm=p[6],
            et0_source="sample_estimate",
        )
        for i, p in enumerate(pattern)
    ]
    return IrrigationWeatherPayload(
        latitude=latitude,
        longitude=longitude,
        timezone=timezone_name,
        source="sample",
        provider="sample_fallback",
        is_fallback=True,
        notice="Live Open-Meteo weather could not be reached. Showing clearly labeled sample winter forecast assumptions.",
        days=days,
    )


def _default_get(url: str, params: dict, timeout: float) -> tuple[int, dict]:
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(url, params=params)
        return resp.status_code, resp.json()


class IrrigationWeatherService:
    def __init__(
        self,
        *,
        http_get: Callable[[str, dict, float], tuple[int, dict]] | None = None,
        timeout_seconds: float = 8.0,
        cache_ttl_seconds: float = CACHE_TTL_SECONDS,
    ) -> None:
        self._http_get = http_get or _default_get
        self._timeout = timeout_seconds
        self._ttl = cache_ttl_seconds
        self._cache: dict[tuple[float, float, str, date], tuple[float, IrrigationWeatherPayload]] = {}

    def get_forecast(
        self,
        *,
        latitude: float,
        longitude: float,
        timezone_name: str = "Asia/Kolkata",
        start_date: date | None = None,
        allow_fallback: bool = True,
    ) -> IrrigationWeatherPayload:
        start = start_date or date.today()
        cache_key = (round(latitude, 3), round(longitude, 3), timezone_name, start)
        cached = self._cache.get(cache_key)
        if cached and (time.monotonic() - cached[0]) < self._ttl:
            return cached[1]

        params = {
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone_name,
            "forecast_days": 7,
            "daily": ",".join(
                [
                    "temperature_2m_min",
                    "temperature_2m_max",
                    "relative_humidity_2m_mean",
                    "precipitation_sum",
                    "wind_speed_10m_max",
                    "shortwave_radiation_sum",
                    "et0_fao_evapotranspiration",
                ]
            ),
        }

        try:
            status_code, body = self._http_get(OPEN_METEO_URL, params, self._timeout)
            if status_code != 200 or not isinstance(body, dict) or "daily" not in body:
                raise RuntimeError(f"Open-Meteo returned status {status_code}")
            daily = body["daily"]
            times = daily.get("time") or []
            if not times:
                raise RuntimeError("Open-Meteo returned empty daily forecast")

            days: list[IrrigationWeatherDay] = []
            for idx, day_str in enumerate(times[:7]):
                d = date.fromisoformat(str(day_str))
                t_min = float((daily.get("temperature_2m_min") or [8.0])[idx] or 0.0)
                t_max = float((daily.get("temperature_2m_max") or [20.0])[idx] or max(t_min + 4.0, 12.0))
                rh_list = daily.get("relative_humidity_2m_mean") or []
                rh = float(rh_list[idx]) if idx < len(rh_list) and rh_list[idx] is not None else 65.0
                rain_list = daily.get("precipitation_sum") or []
                rain = max(0.0, float(rain_list[idx] or 0.0)) if idx < len(rain_list) else 0.0
                wind_list = daily.get("wind_speed_10m_max") or []
                wind = max(0.0, float(wind_list[idx] or 0.0)) if idx < len(wind_list) else 6.0
                rad_list = daily.get("shortwave_radiation_sum") or []
                rad = max(0.0, float(rad_list[idx] or 0.0)) if idx < len(rad_list) else 11.0
                et0_list = daily.get("et0_fao_evapotranspiration") or []
                raw_et0 = et0_list[idx] if idx < len(et0_list) else None
                if raw_et0 is not None:
                    et0_val = round(max(0.0, float(raw_et0)), 2)
                    et0_src: Literal["open_meteo_penman_monteith", "hargreaves_fallback", "sample_estimate"] = "open_meteo_penman_monteith"
                else:
                    et0_val = _hargreaves_et0(d, latitude, t_min, t_max)
                    et0_src = "hargreaves_fallback"

                days.append(
                    IrrigationWeatherDay(
                        day=d,
                        min_temp_c=round(t_min, 1),
                        max_temp_c=round(t_max, 1),
                        mean_humidity_pct=round(max(0.0, min(100.0, rh)), 1),
                        rain_mm=round(rain, 1),
                        wind_speed_max_kmh=round(wind, 1),
                        solar_radiation_mj_m2=round(rad, 2),
                        et0_mm=et0_val,
                        et0_source=et0_src,
                    )
                )

            payload = IrrigationWeatherPayload(
                latitude=latitude,
                longitude=longitude,
                timezone=timezone_name,
                source="live",
                provider="open-meteo",
                is_fallback=False,
                notice=None,
                days=days,
            )
            self._cache[cache_key] = (time.monotonic(), payload)
            return payload
        except Exception as exc:
            if not allow_fallback:
                raise RuntimeError(f"Open-Meteo weather unavailable: {exc}") from exc
            return _sample_winter_weather(latitude, longitude, timezone_name, start)
