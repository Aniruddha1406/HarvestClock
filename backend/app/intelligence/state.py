"""Typed LangGraph state and shared provenance/evidence models for HarvestClock intelligence."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, TypedDict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field

RequestKind = Literal["optimize", "simulate", "replan", "weather", "markets", "chat"]
Freshness = Literal["fresh", "stale", "demo"]
SourceLiteral = Literal["demo", "live"]


def get_ist_timezone() -> timezone | ZoneInfo:
    """Return Asia/Kolkata timezone, falling back to fixed +05:30 if tzdata is absent."""
    try:
        return ZoneInfo("Asia/Kolkata")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def now_ist() -> datetime:
    """Return the current timestamp localized to Asia/Kolkata."""
    return datetime.now(tz=get_ist_timezone())


def _format_indian_int(value: int) -> str:
    """Format a non-negative integer using Indian numbering grouping (e.g., 1,51,800)."""
    digits = str(value)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.append(head[-2:])
        head = head[:-2]
    if head:
        groups.append(head)
    return ",".join(reversed(groups)) + "," + tail


def paise_to_inr_display(paise: int) -> str:
    """Format integer paise as an Indian-grouped INR string without floating-point drift."""
    sign = "-" if paise < 0 else ""
    abs_paise = abs(paise)
    rupees, rem_paise = divmod(abs_paise, 100)
    rupees_str = _format_indian_int(rupees)
    if rem_paise == 0:
        return f"{sign}₹{rupees_str}"
    return f"{sign}₹{rupees_str}.{rem_paise:02d}"


class DataProvenance(BaseModel):
    """Explicit origin, freshness, and fallback metadata for external or demo data."""

    model_config = ConfigDict(extra="forbid")

    source: SourceLiteral
    provider: str = Field(min_length=1, max_length=120)
    as_of: date
    fetched_at: datetime
    observation_date: date | None = None
    freshness: Freshness = "demo"
    is_fallback: bool = False
    is_stale: bool = False
    cache_hit: bool = False
    is_historical_observation: bool = False
    is_forecast: bool = False
    is_unvalidated_demo_assumption: bool = False
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class EvidencePacket(BaseModel):
    """Deterministic, verified facts assembled for explanation generation."""

    model_config = ConfigDict(extra="forbid")

    request_kind: RequestKind
    farm_id: str = Field(min_length=1, max_length=64)
    farm_name: str = Field(min_length=1, max_length=2000)
    location: str = Field(min_length=1, max_length=500)
    as_of: date
    through: date | None = None
    has_demo_data: bool = True
    has_fallback_data: bool = False
    has_stale_data: bool = False
    plan_summary: dict[str, Any] | None = None
    prior_plan_summary: dict[str, Any] | None = None
    simulation_summary: dict[str, Any] | None = None
    crisis_summary: dict[str, Any] | None = None
    weather_highlights: list[str] = Field(default_factory=list)
    winter_alerts: list[dict[str, Any]] = Field(default_factory=list)
    market_highlights: list[str] = Field(default_factory=list)
    crop_windows: list[dict[str, Any]] = Field(default_factory=list)
    provenance_notes: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class IntelligenceState(TypedDict, total=False):
    """Typed LangGraph state coordinating weather, market, optimization, and Bedrock explanation."""

    request_kind: RequestKind
    farm_id: str
    farm: dict[str, Any]
    as_of: str
    through: str | None
    language: str
    weather_forecast: dict[str, Any] | None
    weather_report: dict[str, Any] | None
    markets: dict[str, Any] | None
    market_report: dict[str, Any] | None
    plan: dict[str, Any] | None
    prior_plan: dict[str, Any] | None
    simulation: dict[str, Any] | None
    crisis_event: dict[str, Any] | None
    evidence: dict[str, Any] | None
    explanation: dict[str, Any] | None
    provenance: dict[str, Any]
    warnings: list[str]
    errors: list[str]


def _serialize(value: Any) -> Any:
    """Convert Pydantic models into JSON-safe dicts while leaving dicts untouched."""
    if value is None:
        return None
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return value


def create_initial_state(
    *,
    request_kind: RequestKind,
    farm: BaseModel | dict[str, Any],
    as_of: date | str,
    through: date | str | None = None,
    language: str = "en",
    weather_forecast: BaseModel | dict[str, Any] | None = None,
    weather_report: BaseModel | dict[str, Any] | None = None,
    markets: BaseModel | dict[str, Any] | None = None,
    market_report: BaseModel | dict[str, Any] | None = None,
    plan: BaseModel | dict[str, Any] | None = None,
    prior_plan: BaseModel | dict[str, Any] | None = None,
    simulation: BaseModel | dict[str, Any] | None = None,
    crisis_event: BaseModel | dict[str, Any] | None = None,
) -> IntelligenceState:
    """Build a normalized IntelligenceState dictionary for workflow or advisor entry points."""
    farm_dict = _serialize(farm)
    as_of_str = as_of.isoformat() if isinstance(as_of, date) else as_of
    through_str = through.isoformat() if isinstance(through, date) else through

    return IntelligenceState(
        request_kind=request_kind,
        farm_id=str(farm_dict.get("id", "")),
        farm=farm_dict,
        as_of=as_of_str,
        through=through_str,
        language=language,
        weather_forecast=_serialize(weather_forecast),
        weather_report=_serialize(weather_report),
        markets=_serialize(markets),
        market_report=_serialize(market_report),
        plan=_serialize(plan),
        prior_plan=_serialize(prior_plan),
        simulation=_serialize(simulation),
        crisis_event=_serialize(crisis_event),
        evidence=None,
        explanation=None,
        provenance={},
        warnings=[],
        errors=[],
    )
