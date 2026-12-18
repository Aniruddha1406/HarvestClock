"""AGMARKNET/data.gov.in and demonstration fixture market intelligence providers."""
from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..models import v1
from .state import DataProvenance, Freshness, SourceLiteral, now_ist
from .weather import HttpGetter, _default_http_get

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKETS_FIXTURE_PATH = REPO_ROOT / "contracts" / "fixtures" / "get_markets.response.json"


class MarketDataError(RuntimeError):
    """Raised when a live market provider fails, times out, or returns invalid records."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class MarketLocation(BaseModel):
    """Geographic and mandi identity details for a market."""

    model_config = ConfigDict(extra="forbid")

    state: str = Field(min_length=1, max_length=200)
    district: str = Field(min_length=1, max_length=200)
    mandi_name: str = Field(min_length=1, max_length=200)
    distance_km: float | None = Field(default=None, ge=0)
    is_demo_location: bool = False


class EnrichedQuote(BaseModel):
    """Market price observation with explicit provenance, demand, and transport metadata."""

    model_config = ConfigDict(extra="forbid")

    crop_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    commodity_name: str | None = None
    day: date
    observation_date: date
    price_paise_per_kg: v1.Amount
    price_inr_per_kg: float = Field(ge=0)
    min_price_paise_per_kg: v1.Amount | None = None
    max_price_paise_per_kg: v1.Amount | None = None
    demand_kg: v1.Amount
    demand_is_assumed: bool = True
    transport_cost_paise_per_kg: v1.Amount
    transport_cost_is_assumed: bool = True
    is_historical_observation: bool = True
    is_forecast: Literal[False] = False
    source: SourceLiteral
    freshness: Freshness

    def to_v1_quote(self) -> v1.Quote:
        """Normalize into the strict shared v1.Quote wire contract."""
        return v1.Quote(
            crop_id=self.crop_id,
            day=self.day,
            price_paise_per_kg=self.price_paise_per_kg,
            demand_kg=self.demand_kg,
        )


class EnrichedMarket(BaseModel):
    """Market with location, transport cost, freshness, and dated crop observations."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    name: str = Field(min_length=1, max_length=2000)
    location: MarketLocation
    transport_cost_paise_per_kg: v1.Amount
    transport_cost_is_assumed: bool = True
    quotes: list[EnrichedQuote] = Field(min_length=1)
    source: SourceLiteral
    freshness: Freshness
    latest_observation_date: date

    def to_v1_market(self) -> v1.Market:
        """Normalize into the strict shared v1.Market wire contract."""
        return v1.Market(
            id=self.id,
            name=self.name,
            quotes=[q.to_v1_quote() for q in self.quotes],
            source=self.source,
        )


class MarketTerms(v1.DTO):
    """Optional scenario inputs supplied by the caller for a particular market."""

    available: bool = True
    transport_available: bool = True
    transport_cost_paise_per_kg: v1.Amount | None = None
    handling_cost_paise_per_kg: v1.Amount = 0
    other_cost_paise: v1.Amount = 0


class MarketComparisonRequest(v1.DTO):
    crop_id: v1.Id
    quantity_kg: v1.Positive
    remaining_truck_kg: v1.Amount
    price_overrides_paise_per_kg: dict[v1.Id, v1.Amount] = Field(default_factory=dict)
    market_terms: dict[v1.Id, MarketTerms] = Field(default_factory=dict)


class MarketOption(v1.DTO):
    market_id: v1.Id
    name: str
    location: MarketLocation
    demand_kg: int | None
    required_truck_kg: int
    remaining_truck_kg: int
    saleable_kg: int
    source: SourceLiteral
    freshness: Freshness
    observation_date: date | None
    observed_price_paise_per_kg: int | None
    price_paise_per_kg: int | None
    price_overridden: bool
    assumptions: list[str]
    conflicts: list[str]
    feasible: bool
    rank: int | None = None
    revenue_paise: int | None = None
    transport_cost_paise: int | None = None
    handling_cost_paise: int | None = None
    other_cost_paise: int | None = None
    net_returns_paise: int | None = None


class MarketComparison(v1.DTO):
    farm_id: v1.Id
    crop_id: v1.Id
    as_of: date
    quantity_kg: v1.Positive
    provenance: DataProvenance
    options: list[MarketOption]


class MarketReport(BaseModel):
    """Normalized v1 Markets payload paired with enriched metadata and provenance."""

    model_config = ConfigDict(extra="forbid")

    farm_id: str
    as_of: date
    markets: v1.Markets
    enriched_markets: list[EnrichedMarket]
    provenance: DataProvenance
    missing_crop_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)

    def compare(self, request: MarketComparisonRequest) -> MarketComparison:
        """Compare same-day full-lot alternatives using the farm's remaining truck capacity.

        Fetch the report without a crop filter to include markets missing the selected price.
        The report's `markets` field remains the normalized, dated input for the optimizer.
        """
        market_ids = {market.id for market in self.enriched_markets}
        unknown = (request.price_overrides_paise_per_kg.keys() | request.market_terms.keys()) - market_ids
        if unknown:
            raise ValueError(f"Unknown comparison markets: {', '.join(sorted(unknown))}")

        options = [self._compare_market(market, request) for market in self.enriched_markets]
        options.sort(key=lambda option: (not option.feasible, -(option.net_returns_paise or 0), option.market_id))
        for rank, option in enumerate(options, start=1):
            if option.feasible:
                option.rank = rank
        return MarketComparison(
            farm_id=self.farm_id, crop_id=request.crop_id, as_of=self.as_of,
            quantity_kg=request.quantity_kg, provenance=self.provenance.model_copy(deep=True),
            options=options,
        )

    def _compare_market(self, market: EnrichedMarket, request: MarketComparisonRequest) -> MarketOption:
        quote = max(
            (q for q in market.quotes if q.crop_id == request.crop_id and q.day <= self.as_of
             and q.observation_date <= self.as_of),
            key=lambda q: (q.day, q.observation_date), default=None,
        )
        terms = request.market_terms.get(market.id, MarketTerms())
        override = request.price_overrides_paise_per_kg.get(market.id)
        observed_price = quote.price_paise_per_kg if quote else None
        price = observed_price if override is None else override
        demand = quote.demand_kg if quote else None
        assumptions = ["The full lot is saleable. Handling and other costs default to zero unless supplied."]
        if market.source == "demo":
            assumptions.append("Demonstration inputs are synthetic.")
        if override is not None:
            assumptions.append("Price is a user-supplied scenario override.")
        if quote and quote.demand_is_assumed:
            assumptions.append("Demand is an estimated daily capacity.")
        if quote and quote.observation_date < self.as_of:
            assumptions.append("The last dated quote is used as an estimate for the comparison day.")
        transport_rate = terms.transport_cost_paise_per_kg
        if transport_rate is None and quote:
            transport_rate = quote.transport_cost_paise_per_kg
            if quote.transport_cost_is_assumed:
                assumptions.append("Transportation uses an assumed per-kg rate.")
        elif transport_rate is not None:
            assumptions.append("Transportation uses a user-supplied per-kg rate.")

        conflicts = []
        if not terms.available:
            conflicts.append("Market unavailable.")
        if price is None:
            conflicts.append("Missing crop price.")
        if demand is None:
            conflicts.append("Missing crop demand.")
        elif request.quantity_kg > demand:
            conflicts.append("Insufficient market demand for the full lot.")
        if not terms.transport_available or request.quantity_kg > request.remaining_truck_kg:
            conflicts.append("Insufficient or unavailable transportation for the full lot.")

        saleable = 0 if conflicts else request.quantity_kg
        financials = {}
        if not conflicts and price is not None and transport_rate is not None:
            revenue = saleable * price
            transport = saleable * transport_rate
            handling = saleable * terms.handling_cost_paise_per_kg
            financials = dict(
                revenue_paise=revenue, transport_cost_paise=transport, handling_cost_paise=handling,
                other_cost_paise=terms.other_cost_paise,
                net_returns_paise=revenue - transport - handling - terms.other_cost_paise,
            )
        freshness = quote.freshness if quote else market.freshness
        if self.provenance.is_fallback and self.provenance.is_stale and freshness != "demo":
            freshness = "stale"
        return MarketOption(
            market_id=market.id, name=market.name, location=market.location.model_copy(deep=True),
            demand_kg=demand, required_truck_kg=request.quantity_kg,
            remaining_truck_kg=request.remaining_truck_kg, saleable_kg=saleable, source=market.source,
            freshness=freshness, observation_date=quote.observation_date if quote else None,
            observed_price_paise_per_kg=observed_price, price_paise_per_kg=price,
            price_overridden=override is not None, assumptions=assumptions, conflicts=conflicts,
            feasible=not conflicts, **financials,
        )


class MarketDataProvider(Protocol):
    """Provider interface for retrieving dated market observations for a farm."""

    def get_markets(
        self,
        *,
        farm_id: str,
        as_of: date,
        state: str | None = None,
        district: str | None = None,
        crop_ids: Sequence[str] | None = None,
    ) -> MarketReport:
        """Return market quotes normalized to shared schemas with explicit provenance."""
        ...


DEMO_MARKET_METADATA: dict[str, dict[str, Any]] = {
    "m0": {
        "state": "West Bengal",
        "district": "Hooghly",
        "mandi_name": "Hooghly Demo Market",
        "distance_km": 12.0,
        "transport_cost_paise_per_kg": 100,
    },
    "m1": {
        "state": "West Bengal",
        "district": "Howrah",
        "mandi_name": "Howrah Demo Market",
        "distance_km": 38.0,
        "transport_cost_paise_per_kg": 150,
    },
    "m2": {
        "state": "West Bengal",
        "district": "Kolkata",
        "mandi_name": "Kolkata Demo Market",
        "distance_km": 52.0,
        "transport_cost_paise_per_kg": 200,
    },
}

DEFAULT_COMMODITY_ALIASES: dict[str, str] = {
    "potato": "potato",
    "tomato": "tomato",
    "cauliflower": "cauliflower",
    "carrot": "carrot",
    "strawberry": "strawberry",
    "green peas": "green-peas",
    "green-peas": "green-peas",
    "peas wet": "green-peas",
    "peas(dry)": "green-peas",
    "peas cod": "green-peas",
    "brinjal": "brinjal",
    "chickpea": "chickpea",
    "bengal gram(gram)(whole)": "chickpea",
    "bengal gram (gram)(whole)": "chickpea",
    "kabuli chana(chickpea-white)": "chickpea",
    "gram raw(chholia)": "chickpea",
    "cabbage": "cabbage",
    "onion": "onion",
    "garlic": "garlic",
    "ginger": "ginger",
    "ginger(green)": "ginger",
    "ginger(dry)": "ginger",
    "turmeric": "turmeric",
    "spinach": "spinach",
    "beans": "beans",
    "french beans (frasbean)": "beans",
    "cluster beans": "beans",
    "okra": "okra",
    "bhindi(ladies finger)": "okra",
    "chilli": "chilli",
    "green chilli": "chilli",
    "chilli red": "chilli",
    "radish": "radish",
    "raddish": "radish",
    "turnip": "turnip",
    "wheat": "wheat",
    "rice": "rice",
    "paddy(dhan)(common)": "rice",
    "maize": "maize",
    "mustard": "mustard",
    "cucumber": "cucumber",
    "cucumber(kheera)": "cucumber",
    "pumpkin": "pumpkin",
    "bottle gourd": "bottle-gourd",
    "bitter gourd": "bitter-gourd",
    "coriander": "coriander",
    "coriander(leaves)": "coriander",
    "banana": "banana",
    "mango": "mango",
}


class AgmarknetConfig(BaseModel):
    """Configuration for AGMARKNET/data.gov.in market observations."""

    model_config = ConfigDict(extra="forbid")

    api_key: str | None = None
    resource_id: str = "9ef84268-d588-465a-a308-a864a43d0070"
    base_url: str = "https://api.data.gov.in/resource"
    timeout_seconds: float = Field(default=6.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_backoff_seconds: float = Field(default=0.2, ge=0)
    cache_ttl_seconds: int = Field(default=3600, ge=0)
    stale_after_days: int = Field(default=2, ge=0)
    limit: int = Field(default=100, ge=1, le=1000)
    allow_stale_cache_fallback: bool = True
    default_assumed_demand_kg: v1.Amount = 1000
    default_assumed_transport_cost_paise_per_kg: v1.Amount = 150
    commodity_aliases: dict[str, str] = Field(default_factory=lambda: dict(DEFAULT_COMMODITY_ALIASES))

    @classmethod
    def from_env(cls, **overrides: Any) -> "AgmarknetConfig":
        """Construct configuration from environment variables without hardcoding secrets."""
        api_key = os.getenv("DATA_GOV_IN_API_KEY") or os.getenv("AGMARKNET_API_KEY")
        resource_id = os.getenv("AGMARKNET_RESOURCE_ID") or "9ef84268-d588-465a-a308-a864a43d0070"
        return cls(api_key=api_key, resource_id=resource_id, **overrides)


class FixtureMarketProvider:
    """Deterministic fixture-based provider for the demonstration farm and three markets."""

    def __init__(
        self,
        *,
        fixture_path: Path | None = None,
        market_metadata: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> None:
        self._fixture_path = fixture_path or DEFAULT_MARKETS_FIXTURE_PATH
        self._metadata = {k: dict(v) for k, v in (market_metadata or DEMO_MARKET_METADATA).items()}

    def get_markets(
        self,
        *,
        farm_id: str,
        as_of: date,
        state: str | None = None,
        district: str | None = None,
        crop_ids: Sequence[str] | None = None,
        is_fallback: bool = False,
        error: str | None = None,
        extra_warnings: Sequence[str] = (),
    ) -> MarketReport:
        """Load demonstration market schedules without inventing live prices."""
        del state, district  # Demo fixture covers the frozen Hooghly/Howrah/Kolkata markets.
        raw = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        fixture_markets = v1.Markets.model_validate(raw)
        shift_days = (as_of - fixture_markets.as_of).days
        requested_crops = set(crop_ids) if crop_ids is not None else None

        enriched_markets: list[EnrichedMarket] = []
        observed_crops: set[str] = set()

        for market in fixture_markets.markets:
            meta = self._metadata.get(
                market.id,
                {
                    "state": "West Bengal",
                    "district": market.name,
                    "mandi_name": market.name,
                    "distance_km": None,
                    "transport_cost_paise_per_kg": 150,
                },
            )
            transport_paise = meta["transport_cost_paise_per_kg"]
            quotes: list[EnrichedQuote] = []
            for quote in market.quotes:
                if requested_crops is not None and quote.crop_id not in requested_crops:
                    continue
                observed_crops.add(quote.crop_id)
                shifted_day = quote.day + timedelta(days=shift_days)
                quotes.append(
                    EnrichedQuote(
                        crop_id=quote.crop_id,
                        commodity_name=quote.crop_id.replace("-", " ").title(),
                        day=shifted_day,
                        observation_date=shifted_day,
                        price_paise_per_kg=quote.price_paise_per_kg,
                        price_inr_per_kg=round(quote.price_paise_per_kg / 100.0, 2),
                        demand_kg=quote.demand_kg,
                        demand_is_assumed=True,
                        transport_cost_paise_per_kg=transport_paise,
                        transport_cost_is_assumed=True,
                        is_historical_observation=False,
                        is_forecast=False,
                        source="demo",
                        freshness="demo",
                    )
                )

            if not quotes:
                continue

            enriched_markets.append(
                EnrichedMarket(
                    id=market.id,
                    name=market.name,
                    location=MarketLocation(
                        state=str(meta["state"]),
                        district=str(meta["district"]),
                        mandi_name=str(meta["mandi_name"]),
                        distance_km=meta.get("distance_km"),
                        is_demo_location=True,
                    ),
                    transport_cost_paise_per_kg=transport_paise,
                    transport_cost_is_assumed=True,
                    quotes=quotes,
                    source="demo",
                    freshness="demo",
                    latest_observation_date=max(q.observation_date for q in quotes),
                )
            )

        missing_crops = (
            sorted(c for c in requested_crops if c not in observed_crops)
            if requested_crops is not None
            else []
        )

        warnings = list(extra_warnings)
        if is_fallback:
            warnings.append(
                "Live market feed unavailable; serving labelled demonstration market fixture (not live prices)."
            )
        else:
            warnings.append(
                "Demonstration market prices, demand (1,000 kg/crop/day), and transport costs are synthetic demo data."
            )
        if shift_days != 0:
            warnings.append(
                f"Demo market dates shifted by {shift_days:+d} days from reference fixture date {fixture_markets.as_of.isoformat()}."
            )
        if missing_crops:
            warnings.append(f"No demonstration market quotes available for crops: {', '.join(missing_crops)}.")

        v1_markets = v1.Markets(
            farm_id=farm_id,
            as_of=as_of,
            markets=[m.to_v1_market() for m in enriched_markets],
        )
        provenance = DataProvenance(
            source="demo",
            provider="demo-fixture",
            as_of=as_of,
            fetched_at=now_ist(),
            observation_date=as_of,
            freshness="demo",
            is_fallback=is_fallback,
            is_stale=False,
            cache_hit=False,
            is_historical_observation=False,
            is_forecast=False,
            is_unvalidated_demo_assumption=True,
            warnings=warnings,
            error=error,
        )
        assumptions = [
            "Demo market quotes are synthetic schedules, not live mandi observations or verified price forecasts.",
            "Daily market demand (1,000 kg/crop/market) and transport costs are unvalidated demonstration assumptions.",
        ]
        return MarketReport(
            farm_id=farm_id,
            as_of=as_of,
            markets=v1_markets,
            enriched_markets=enriched_markets,
            provenance=provenance,
            missing_crop_ids=missing_crops,
            assumptions=assumptions,
        )


def _slugify_market_id(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip().lower()).strip("-")
    return (slug or "agmarknet-market")[:64]


def _parse_agmarknet_date(raw_value: Any) -> date:
    if not isinstance(raw_value, str) or not raw_value.strip():
        raise MarketDataError(f"Invalid arrival_date value: {raw_value!r}")
    text = raw_value.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise MarketDataError(f"Unrecognized AGMARKNET arrival_date format: {raw_value!r}")


def _quintal_inr_to_paise_per_kg(raw_value: Any, *, field_name: str, required: bool = True) -> int | None:
    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        if required:
            raise MarketDataError(f"Missing required AGMARKNET price field '{field_name}'.")
        return None
    if isinstance(raw_value, bool):
        raise MarketDataError(f"Invalid boolean in AGMARKNET price field '{field_name}'.")
    try:
        inr_per_quintal = Decimal(str(raw_value))
    except InvalidOperation as exc:
        raise MarketDataError(f"Non-numeric AGMARKNET price '{field_name}': {raw_value!r}") from exc
    if not inr_per_quintal.is_finite() or not 0 <= inr_per_quintal <= 9007199254740991:
        raise MarketDataError(f"Out-of-range AGMARKNET price '{field_name}': {inr_per_quintal}")
    # 1 quintal = 100 kg and 1 INR = 100 paise -> INR/quintal == paise/kg.
    return int(round(inr_per_quintal))


def parse_agmarknet_response(
    payload: Any,
    *,
    farm_id: str,
    as_of: date,
    config: AgmarknetConfig,
    crop_ids: Sequence[str] | None = None,
    fetched_at: datetime | None = None,
) -> MarketReport:
    """Validate and normalize a data.gov.in AGMARKNET JSON payload into MarketReport."""
    if not isinstance(payload, dict):
        raise MarketDataError("AGMARKNET response must be a JSON object.")

    records = payload.get("records")
    if not isinstance(records, list):
        raise MarketDataError("AGMARKNET response missing 'records' list.")
    if not records:
        raise MarketDataError("AGMARKNET returned zero market records.")

    requested_crops = set(crop_ids) if crop_ids is not None else None
    aliases = {k.strip().lower(): v for k, v in config.commodity_aliases.items()}

    grouped: dict[str, dict[str, Any]] = {}
    observed_crops: set[str] = set()
    invalid_records = 0

    for rec in records:
        if not isinstance(rec, dict):
            invalid_records += 1
            continue
        commodity_raw = str(rec.get("commodity", "")).strip()
        market_name = str(rec.get("market", "")).strip()
        state_name = str(rec.get("state", "")).strip() or "Unknown"
        district_name = str(rec.get("district", "")).strip() or market_name or "Unknown"

        if not commodity_raw or not market_name:
            invalid_records += 1
            continue

        crop_id = aliases.get(commodity_raw.lower(), _slugify_market_id(commodity_raw))
        if requested_crops is not None and crop_id not in requested_crops:
            continue

        try:
            obs_date = _parse_agmarknet_date(rec.get("arrival_date"))
            modal_paise = _quintal_inr_to_paise_per_kg(rec.get("modal_price"), field_name="modal_price", required=True)
            min_paise = _quintal_inr_to_paise_per_kg(rec.get("min_price"), field_name="min_price", required=False)
            max_paise = _quintal_inr_to_paise_per_kg(rec.get("max_price"), field_name="max_price", required=False)
        except MarketDataError:
            invalid_records += 1
            continue

        assert modal_paise is not None
        age_days = max(0, (as_of - obs_date).days)
        quote_freshness: Freshness = "stale" if age_days > config.stale_after_days else "fresh"
        market_id = _slugify_market_id(f"{district_name}-{market_name}")

        bucket = grouped.setdefault(
            market_id,
            {
                "id": market_id,
                "name": market_name,
                "location": MarketLocation(
                    state=state_name,
                    district=district_name,
                    mandi_name=market_name,
                    distance_km=None,
                    is_demo_location=False,
                ),
                "quotes": {},
            },
        )
        observed_crops.add(crop_id)
        # Keep the newest observation if multiple varieties/grades appear for the same (market, crop, date).
        dedup_key = (crop_id, obs_date)
        existing = bucket["quotes"].get(dedup_key)
        if existing is None or modal_paise > existing.price_paise_per_kg:
            bucket["quotes"][dedup_key] = EnrichedQuote(
                crop_id=crop_id,
                commodity_name=commodity_raw,
                day=obs_date,
                observation_date=obs_date,
                price_paise_per_kg=modal_paise,
                price_inr_per_kg=round(modal_paise / 100.0, 2),
                min_price_paise_per_kg=min_paise,
                max_price_paise_per_kg=max_paise,
                demand_kg=config.default_assumed_demand_kg,
                demand_is_assumed=True,
                transport_cost_paise_per_kg=config.default_assumed_transport_cost_paise_per_kg,
                transport_cost_is_assumed=True,
                is_historical_observation=True,
                is_forecast=False,
                source="live",
                freshness=quote_freshness,
            )

    if invalid_records == len(records):
        raise MarketDataError("All AGMARKNET records were malformed or unparseable.")

    if not grouped:
        raise MarketDataError("AGMARKNET returned no valid observations matching the requested crops.")

    enriched_markets: list[EnrichedMarket] = []
    all_obs_dates: list[date] = []
    any_stale = False

    for item in grouped.values():
        quotes_sorted = sorted(item["quotes"].values(), key=lambda q: (q.observation_date, q.crop_id))
        latest_obs = max(q.observation_date for q in quotes_sorted)
        all_obs_dates.append(latest_obs)
        market_is_stale = any(q.freshness == "stale" for q in quotes_sorted)
        if market_is_stale:
            any_stale = True
        enriched_markets.append(
            EnrichedMarket(
                id=item["id"],
                name=item["name"],
                location=item["location"],
                transport_cost_paise_per_kg=config.default_assumed_transport_cost_paise_per_kg,
                transport_cost_is_assumed=True,
                quotes=quotes_sorted,
                source="live",
                freshness="stale" if market_is_stale else "fresh",
                latest_observation_date=latest_obs,
            )
        )

    missing_crops = (
        sorted(c for c in requested_crops if c not in observed_crops)
        if requested_crops is not None
        else []
    )
    overall_latest = max(all_obs_dates)
    warnings: list[str] = [
        "AGMARKNET prices are dated historical/current mandi arrival observations, not future price forecasts."
    ]
    if any_stale:
        warnings.append(
            f"One or more AGMARKNET observations are older than {config.stale_after_days} days relative to {as_of.isoformat()}."
        )
    if missing_crops:
        warnings.append(
            f"No live AGMARKNET observations found for crops: {', '.join(missing_crops)}; no prices were invented."
        )
    if invalid_records > 0:
        warnings.append(f"Skipped {invalid_records} malformed AGMARKNET record(s).")

    v1_markets = v1.Markets(
        farm_id=farm_id,
        as_of=as_of,
        markets=[m.to_v1_market() for m in enriched_markets],
    )
    provenance = DataProvenance(
        source="live",
        provider="agmarknet",
        as_of=as_of,
        fetched_at=fetched_at or now_ist(),
        observation_date=overall_latest,
        freshness="stale" if any_stale else "fresh",
        is_fallback=False,
        is_stale=any_stale,
        cache_hit=False,
        is_historical_observation=True,
        is_forecast=False,
        is_unvalidated_demo_assumption=False,
        warnings=warnings,
    )
    assumptions = [
        "Prices reflect observed AGMARKNET mandi arrival rates converted from INR/quintal to integer paise/kg.",
        "Market buyer demand and farm-to-mandi transport costs are configured assumptions (not reported by AGMARKNET).",
    ]
    return MarketReport(
        farm_id=farm_id,
        as_of=as_of,
        markets=v1_markets,
        enriched_markets=enriched_markets,
        provenance=provenance,
        missing_crop_ids=missing_crops,
        assumptions=assumptions,
    )


class AgmarknetMarketProvider:
    """Live AGMARKNET/data.gov.in provider with TTL caching, retries, and fixture fallback."""

    def __init__(
        self,
        config: AgmarknetConfig | None = None,
        *,
        http_get: HttpGetter | None = None,
        fallback_provider: FixtureMarketProvider | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.config = config or AgmarknetConfig.from_env()
        self._http_get = http_get or _default_http_get
        self._fallback = fallback_provider or FixtureMarketProvider()
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._cache: dict[tuple[str | None, str | None, tuple[str, ...], date], tuple[float, MarketReport]] = {}

    def clear_cache(self) -> None:
        """Clear all cached AGMARKNET market reports."""
        self._cache.clear()

    def _cache_key(
        self,
        state: str | None,
        district: str | None,
        crop_ids: Sequence[str] | None,
        as_of: date,
    ) -> tuple[str | None, str | None, tuple[str, ...], date]:
        crops_key = tuple(sorted(crop_ids)) if crop_ids else ()
        return (state, district, crops_key, as_of)

    def _fetch_live_scope(
        self,
        *,
        farm_id: str,
        as_of: date,
        state: str | None,
        district: str | None,
        crop_ids: Sequence[str] | None,
    ) -> MarketReport:
        if not self.config.api_key or not self.config.api_key.strip():
            raise MarketDataError("AGMARKNET/data.gov.in API credentials are not configured.", retryable=False)

        url = f"{self.config.base_url.rstrip('/')}/{self.config.resource_id}"
        params: dict[str, Any] = {
            "api-key": self.config.api_key,
            "format": "json",
            "limit": self.config.limit,
        }
        if state:
            params["filters[state]"] = state
        if district:
            params["filters[district]"] = district

        attempts = self.config.max_retries + 1
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                status_code, payload = self._http_get(url, params, self.config.timeout_seconds)
                if status_code == 200:
                    return parse_agmarknet_response(
                        payload,
                        farm_id=farm_id,
                        as_of=as_of,
                        config=self.config,
                        crop_ids=crop_ids,
                    )
                retryable = status_code >= 500 or status_code == 429
                last_exc = MarketDataError(
                    f"AGMARKNET returned HTTP {status_code}.",
                    retryable=retryable,
                )
                if not retryable:
                    raise last_exc
            except MarketDataError as exc:
                last_exc = exc
                if not exc.retryable:
                    raise
            except Exception as exc:  # noqa: BLE001 - normalize transport exceptions
                # Transport exceptions may include the request URL and its API key.
                last_exc = MarketDataError(
                    f"AGMARKNET transport failed ({type(exc).__name__}).", retryable=True
                )

            if attempt + 1 < attempts and self.config.retry_backoff_seconds > 0:
                self._sleep(self.config.retry_backoff_seconds * (attempt + 1))

        raise last_exc or MarketDataError("AGMARKNET request failed.")

    def _fetch_live(
        self,
        *,
        farm_id: str,
        as_of: date,
        state: str | None,
        district: str | None,
        crop_ids: Sequence[str] | None,
    ) -> MarketReport:
        scopes: list[tuple[str | None, str | None, str | None]] = [(state, district, None)]
        if district:
            scopes.append(
                (
                    state,
                    None,
                    f"No AGMARKNET records found for district {district}; showing {state or 'regional'} markets.",
                )
            )
        if state:
            scopes.append(
                (
                    None,
                    None,
                    f"No AGMARKNET records found for {state}; showing national markets.",
                )
            )

        last_empty_exc: MarketDataError | None = None
        for scope_state, scope_district, scope_warning in scopes:
            try:
                report = self._fetch_live_scope(
                    farm_id=farm_id,
                    as_of=as_of,
                    state=scope_state,
                    district=scope_district,
                    crop_ids=crop_ids,
                )
                if scope_warning:
                    report.provenance.warnings.append(scope_warning)
                return report
            except MarketDataError as exc:
                msg = str(exc)
                if "zero market records" in msg or "no valid observations matching" in msg:
                    last_empty_exc = exc
                    continue
                raise
        raise last_empty_exc or MarketDataError("AGMARKNET returned zero market records.")

    def get_markets(
        self,
        *,
        farm_id: str,
        as_of: date,
        state: str | None = None,
        district: str | None = None,
        crop_ids: Sequence[str] | None = None,
        use_live: bool = True,
        allow_fallback: bool = True,
    ) -> MarketReport:
        """Retrieve market observations from AGMARKNET, falling back to cache or demo fixtures."""
        if not use_live:
            return self._fallback.get_markets(
                farm_id=farm_id,
                as_of=as_of,
                state=state,
                district=district,
                crop_ids=crop_ids,
                is_fallback=False,
            )

        key = self._cache_key(state, district, crop_ids, as_of)
        now_mono = self._clock()
        cached_entry = self._cache.get(key)
        if cached_entry is not None:
            expires_at, cached_report = cached_entry
            if now_mono < expires_at:
                report = cached_report.model_copy(deep=True)
                report.farm_id = farm_id
                report.markets.farm_id = farm_id
                report.provenance.cache_hit = True
                report.provenance.is_fallback = False
                return report

        try:
            live_report = self._fetch_live(
                farm_id=farm_id,
                as_of=as_of,
                state=state,
                district=district,
                crop_ids=crop_ids,
            )
            if self.config.cache_ttl_seconds > 0:
                self._cache[key] = (now_mono + self.config.cache_ttl_seconds, live_report.model_copy(deep=True))
            return live_report
        except Exception as exc:  # noqa: BLE001 - guarantee explicit fallback on any failure
            if not allow_fallback:
                if isinstance(exc, MarketDataError):
                    raise
                raise MarketDataError(f"AGMARKNET request failed: {exc}", retryable=True) from exc
            if cached_entry is not None and self.config.allow_stale_cache_fallback:
                _, stale_report = cached_entry
                report = stale_report.model_copy(deep=True)
                report.farm_id = farm_id
                report.markets.farm_id = farm_id
                report.provenance.provider = "agmarknet-cache"
                report.provenance.cache_hit = True
                report.provenance.is_stale = True
                report.provenance.is_fallback = True
                report.provenance.freshness = "stale"
                report.provenance.error = str(exc)
                report.provenance.warnings.append(
                    f"Live AGMARKNET call failed ({exc}); serving stale cached market observations."
                )
                return report

            return self._fallback.get_markets(
                farm_id=farm_id,
                as_of=as_of,
                state=state,
                district=district,
                crop_ids=crop_ids,
                is_fallback=True,
                error=str(exc),
            )
