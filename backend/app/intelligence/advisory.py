"""Proactive farm advisories (weather, composting, pesticide safety) and grounded AI assistant."""
from __future__ import annotations

import json
import os
from datetime import date
from typing import Literal

import httpx
from pydantic import ConfigDict, Field

from ..models import v1 as dto
from .state import now_ist
from .weather import WeatherReport

AdvisoryCategory = Literal["weather", "spray", "composting", "harvest"]
AdvisorySeverity = Literal["alert", "caution", "tip"]


class FarmAdvisory(dto.DTO):
    id: str
    category: AdvisoryCategory
    severity: AdvisorySeverity
    title: str
    detail: str
    crop_ids: list[str] = Field(default_factory=list)


class FarmAdvisoriesResponse(dto.DTO):
    farm_id: dto.Id
    as_of: date
    weather_summary: str
    advisories: list[FarmAdvisory]


_COMPOST_GUIDE: dict[str, tuple[str, str]] = {
    "cauliflower": (
        "Compost cauliflower outer leaves & stems",
        "Chop leftover cauliflower leaves and stalks into 5 cm pieces and layer with 2–3 parts dry paddy straw or husk so the pile stays aerated.",
    ),
    "green-peas": (
        "Use green-pea haulms as nitrogen-rich compost greens",
        "Pea vines are rich in nitrogen; mix them with dry straw or fallen leaves in a 1:2 ratio to speed up compost breakdown for your next crop.",
    ),
    "carrot": (
        "Compost healthy carrot tops",
        "Shred carrot tops and blend with dry carbon-rich bedding (straw or sawdust) to avoid matting and odor.",
    ),
    "strawberry": (
        "Compost trimmed strawberry runners (disease-free only)",
        "Only compost clean, mold-free strawberry trimmings; discard any berries or leaves showing gray mold outside the compost pit.",
    ),
    "potato": (
        "Avoid cold-composting potato vines",
        "Do not put potato haulms into a backyard compost pile if any blight spots are visible—blight spores survive cold piles and can reinfect next season.",
    ),
    "tomato": (
        "Keep tomato vines out of cold compost",
        "Avoid composting tomato stems/leaves if wilt or blight is present; remove and dispose of infected vines away from your beds.",
    ),
}

_POLLINATOR_CROPS = {"strawberry", "tomato", "green-peas"}
_FROST_SENSITIVE = {"strawberry", "tomato", "green-peas"}
_BLIGHT_PRONE = {"potato", "tomato"}


def _crop_key(crop: dto.Crop) -> str:
    slug = crop.id.lower()
    if slug in _COMPOST_GUIDE:
        return slug
    name = crop.name.strip().lower().replace(" ", "-")
    return name


def build_farm_advisories(
    farm: dto.Farm,
    weather: WeatherReport | None,
    *,
    as_of: date | None = None,
) -> FarmAdvisoriesResponse:
    """Generate deterministic weather, spray-safety, composting, and harvest advisories for a farm."""
    ref_day = as_of or (weather.as_of if weather else now_ist().date())
    advisories: list[FarmAdvisory] = []

    crops_by_key = {_crop_key(c): c for c in farm.crops}
    weather_summary = "No forecast loaded; showing crop-specific composting and spray safety guidance."

    if weather and weather.days:
        next_days = weather.days[:3]
        min_temp = min(d.min_temp_c for d in next_days)
        max_frost = max(d.frost_risk_pct for d in next_days)
        total_rain = round(sum(d.rain_mm for d in next_days), 1)
        weather_summary = (
            f"Next 3 days: min {min_temp}°C, peak frost risk {max_frost}%, expected rain {total_rain} mm."
        )

        # 1. Frost / cold protection
        sensitive_present = [c.id for k, c in crops_by_key.items() if k in _FROST_SENSITIVE]
        if max_frost >= 35 or min_temp <= 6.0:
            names = ", ".join(crops_by_key[k].name for k in crops_by_key if k in _FROST_SENSITIVE) or "sensitive crops"
            advisories.append(
                FarmAdvisory(
                    id="weather-frost-prep",
                    category="weather",
                    severity="alert" if max_frost >= 50 or min_temp <= 4.0 else "caution",
                    title="Protect frost-sensitive beds before cold nights",
                    detail=(
                        f"Forecast drops to {min_temp}°C ({max_frost}% frost risk). Cover {names} in the evening with "
                        "dry straw mulch or low poly-tunnels, and avoid heavy pruning right before a cold night."
                    ),
                    crop_ids=sensitive_present,
                )
            )

        # 2. Rain & spray wash-off
        rainy_days = [d.day.isoformat() for d in next_days if d.rain_mm >= 1.5]
        if rainy_days:
            advisories.append(
                FarmAdvisory(
                    id="weather-rain-spray-hold",
                    category="spray",
                    severity="alert",
                    title="Hold foliar sprays before rain",
                    detail=(
                        f"Rain is forecast on {', '.join(rainy_days)} ({total_rain} mm over 3 days). "
                        "Avoid spraying pesticides or micronutrients—rain will wash them off. Clear field drains and pick ripe fruit early."
                    ),
                    crop_ids=[c.id for c in farm.crops],
                )
            )

        # 3. Fog / fungal scouting
        has_fog = any(s.scenario == "dense_fog" for s in weather.winter_signals)
        blight_crops = [c.id for k, c in crops_by_key.items() if k in _BLIGHT_PRONE]
        if has_fog and blight_crops:
            advisories.append(
                FarmAdvisory(
                    id="weather-fog-blight-scout",
                    category="weather",
                    severity="caution",
                    title="Scout potato & tomato leaves after dense fog",
                    detail=(
                        "Dense winter fog increases leaf wetness and late-blight pressure. Inspect lower leaves once fog clears "
                        "and remove early spotted leaflets before they spread."
                    ),
                    crop_ids=blight_crops,
                )
            )

    # 4. Pre-harvest interval & pollinator-safe pesticide rules
    near_harvest = [
        c for c in farm.crops if c.window_start <= date.fromordinal(ref_day.toordinal() + 7) and c.window_end >= ref_day
    ]
    if near_harvest:
        advisories.append(
            FarmAdvisory(
                id="spray-phi-guard",
                category="spray",
                severity="alert",
                title="Avoid synthetic chemical sprays near harvest",
                detail=(
                    f"{', '.join(c.name for c in near_harvest)} enter or are inside their harvest window within 7 days. "
                    "Respect Pre-Harvest Intervals (PHI): switch to zero-PHI physical controls (yellow sticky traps, pheromone traps, hand-picking) "
                    "and never apply banned or Class I pesticides. Check product labels or your local KVK for exact rules."
                ),
                crop_ids=[c.id for c in near_harvest],
            )
        )

    pollinator_crops = [c for k, c in crops_by_key.items() if k in _POLLINATOR_CROPS]
    if pollinator_crops:
        advisories.append(
            FarmAdvisory(
                id="spray-pollinator-safety",
                category="spray",
                severity="caution",
                title="Protect bees when managing pests on flowering crops",
                detail=(
                    f"For {', '.join(c.name for c in pollinator_crops)}, avoid daytime broad-spectrum insecticides while flowers are open. "
                    "If bio-sprays like neem oil are needed, apply only at dusk when bees are not foraging, and avoid mixing incompatible chemicals."
                ),
                crop_ids=[c.id for c in pollinator_crops],
            )
        )

    # 5. Farm-specific composting tips
    for key, crop in crops_by_key.items():
        guide = _COMPOST_GUIDE.get(key)
        if guide:
            title, detail = guide
            advisories.append(
                FarmAdvisory(
                    id=f"compost-{crop.id}",
                    category="composting",
                    severity="tip",
                    title=title,
                    detail=detail,
                    crop_ids=[crop.id],
                )
            )

    if not any(a.category == "composting" for a in advisories) and farm.crops:
        advisories.append(
            FarmAdvisory(
                id="compost-general",
                category="composting",
                severity="tip",
                title="Turn healthy crop residue into next-season compost",
                detail=(
                    "Mix 1 part fresh green crop residue with 2–3 parts dry straw or husk, keep moist like a wrung sponge, "
                    "and exclude any diseased vines so pathogens do not carry over."
                ),
                crop_ids=[c.id for c in farm.crops],
            )
        )

    return FarmAdvisoriesResponse(
        farm_id=farm.id,
        as_of=ref_day,
        weather_summary=weather_summary,
        advisories=advisories,
    )


def answer_farm_question(
    farm: dto.Farm,
    message: str,
    language: str,
    *,
    weather: WeatherReport | None = None,
    markets: dto.Markets | None = None,
) -> dto.AIExplanation:
    """Answer a farmer's question grounded in farm crops, weather, markets, and agronomy rules."""
    advisory_report = build_farm_advisories(farm, weather)
    facts = [f"[{a.category}] {a.title}: {a.detail}" for a in advisory_report.advisories]
    market_names = [m.name for m in (markets.markets if markets else [])][:6]

    context = {
        "farm": {
            "name": farm.name,
            "location": f"{farm.district}, {farm.state}",
            "workers": farm.resources.workers,
            "truck_kg_per_day": farm.resources.truck_kg_per_day,
            "storage_kg": farm.resources.storage.capacity_kg,
            "crops": [
                {
                    "name": c.name,
                    "quantity_kg": c.quantity_kg,
                    "window": f"{c.window_start.isoformat()} to {c.window_end.isoformat()}",
                }
                for c in farm.crops
            ],
        },
        "weather_summary": advisory_report.weather_summary,
        "markets_available": market_names,
        "advisories": facts,
    }

    provider_name = os.getenv("LLM_PROVIDER", "mock").strip().lower()
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = (os.getenv("OPENAI_BASE_URL") or "https://bedrock-mantle.ap-southeast-2.api.aws/v1").rstrip("/")
    model_id = os.getenv("BEDROCK_MODEL_ID") or "openai.gpt-oss-20b"

    if provider_name in {"mantle", "bedrock"} and api_key:
        try:
            lang_hint = {"hi": "Hindi", "bn": "Bengali", "en": "English"}.get(language.lower(), language)
            resp = httpx.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model_id,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                f"You are HarvestClock's farm advisor. Reply in {lang_hint}. "
                                "Answer the farmer's question using ONLY the provided farm data, weather summary, market names, and curated advisories. "
                                "Be practical, concise, and safe: never invent pesticide dosages or unverified prices; remind the farmer to check product labels or local KVK for exact chemical rates. "
                                "Return JSON with keys: summary (string, 2-4 sentences) and reasons (array of 2-4 short bullet strings)."
                            ),
                        },
                        {
                            "role": "user",
                            "content": json.dumps({"question": message, "farm_context": context}, ensure_ascii=False),
                        },
                    ],
                    "temperature": 0.2,
                    "max_tokens": 500,
                },
                timeout=float(os.getenv("BEDROCK_TIMEOUT_SECONDS", "15")),
            )
            resp.raise_for_status()
            raw_text = (resp.json()["choices"][0]["message"].get("content") or "").strip()
            cleaned = raw_text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            summary = str(parsed.get("summary") or "").strip()
            reasons = [str(r).strip() for r in parsed.get("reasons", []) if str(r).strip()]
            if summary and reasons:
                return dto.AIExplanation(
                    summary=summary[:2000],
                    reasons=[r[:2000] for r in reasons[:5]],
                    assumptions=[
                        f"Grounded in {farm.name} ({farm.district}) crops and weather.",
                        "Pesticide dosages are omitted; verify product labels or local KVK guidance.",
                    ],
                    generator="bedrock",
                )
        except Exception:
            pass

    # Deterministic grounded fallback when mock mode or LLM call is unavailable
    q_lower = message.lower()
    matched = [
        a for a in advisory_report.advisories
        if any(word in (a.title + " " + a.detail + " " + a.category).lower() for word in q_lower.split() if len(word) > 2)
    ] or advisory_report.advisories[:3]

    summary = matched[0].detail if matched else advisory_report.weather_summary
    reasons = [f"{a.title}: {a.detail}" for a in matched[:3]] or [advisory_report.weather_summary]
    return dto.AIExplanation(
        summary=summary[:2000],
        reasons=[r[:2000] for r in reasons],
        assumptions=[
            f"Grounded in {farm.name} ({farm.district}) crops and weather.",
            "Verify exact pesticide dosages on product labels or with your local KVK.",
        ],
        generator="rules",
    )
