"""Grounded evidence assembly, configurable Bedrock client interface, and deterministic fallback advisor."""
from __future__ import annotations

import json
import os
import re
from datetime import date
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..models import v1
from .state import EvidencePacket, IntelligenceState, paise_to_inr_display

DEMO_ASSUMPTION_TEXT = "Demo data is synthetic West Bengal demonstration data, not verified live farm observations."
FALLBACK_ASSUMPTION_TEXT = "External weather or market service failed; deterministic fallback data was used."
STALE_ASSUMPTION_TEXT = "One or more cached external inputs are stale; verify live conditions before execution."
WINTER_ASSUMPTION_TEXT = (
    "Winter hazard thresholds and crop-loss impacts are unvalidated demonstration assumptions."
)


class BedrockUnavailableError(RuntimeError):
    """Raised when Amazon Bedrock is disabled, unconfigured, or unreachable."""


class BedrockResponseError(RuntimeError):
    """Raised when Amazon Bedrock returns malformed, invalid, or ungrounded output."""


class BedrockConfig(BaseModel):
    """Configuration for optional Amazon Bedrock explanation generation."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    region_name: str = Field(default="ap-south-1", min_length=1)
    model_id: str = Field(default="amazon.nova-lite-v1:0", min_length=1)
    timeout_seconds: float = Field(default=10.0, gt=0)
    max_retries: int = Field(default=1, ge=0, le=5)
    max_tokens: int = Field(default=512, ge=64, le=4096)
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)

    @classmethod
    def from_env(cls, **overrides: Any) -> "BedrockConfig":
        """Build BedrockConfig from environment variables without storing credentials."""
        enabled = os.getenv("LLM_PROVIDER", "mock").strip().lower() in ("bedrock", "mantle")
        region = os.getenv("BEDROCK_REGION") or os.getenv("AWS_REGION") or "ap-south-1"
        model_id = os.getenv("BEDROCK_MODEL_ID") or "amazon.nova-lite-v1:0"
        timeout_raw = os.getenv("BEDROCK_TIMEOUT_SECONDS")
        retries_raw = os.getenv("BEDROCK_MAX_RETRIES")
        kwargs: dict[str, Any] = {
            "enabled": enabled,
            "region_name": region,
            "model_id": model_id,
        }
        if timeout_raw:
            kwargs["timeout_seconds"] = float(timeout_raw)
        if retries_raw:
            kwargs["max_retries"] = int(retries_raw)
        kwargs.update(overrides)
        return cls(**kwargs)


class BedrockRuntimeClient(Protocol):
    """Protocol matching boto3 bedrock-runtime converse() for dependency injection."""

    def converse(
        self,
        *,
        modelId: str,
        messages: list[dict[str, Any]],
        system: list[dict[str, Any]],
        inferenceConfig: dict[str, Any],
    ) -> dict[str, Any]:
        """Invoke a Bedrock foundation model using the Converse API."""
        ...


class AdvisorResult(BaseModel):
    """Explanation result paired with the evidence packet and fallback provenance."""

    model_config = ConfigDict(extra="forbid")

    explanation: v1.AIExplanation
    evidence: EvidencePacket
    used_fallback: bool = False
    bedrock_attempted: bool = False
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


def _truncate(text: str, limit: int = 2000) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


def _parse_iso_date(value: Any, fallback: date) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return fallback
    return fallback


def _summarize_plan(plan: dict[str, Any] | None, crops_by_id: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    if not isinstance(plan, dict):
        return None
    totals = plan.get("totals") or {}
    allocations = plan.get("allocations") or []
    revenue_paise = int(totals.get("revenue_paise", 0))
    cost_paise = int(totals.get("cost_paise", 0))
    net_paise = int(totals.get("net_paise", revenue_paise - cost_paise))

    total_kg = sum(int(a.get("quantity_kg", 0)) for a in allocations if isinstance(a, dict))
    daily_workers: dict[str, int] = {}
    daily_shipped: dict[str, int] = {}
    brief_allocs: list[dict[str, Any]] = []

    for alloc in allocations:
        if not isinstance(alloc, dict):
            continue
        cid = str(alloc.get("crop_id", ""))
        hday = str(alloc.get("harvest_day", ""))
        sday = str(alloc.get("sale_day", ""))
        qty = int(alloc.get("quantity_kg", 0))
        workers = int(alloc.get("workers", 0))
        if hday:
            daily_workers[hday] = daily_workers.get(hday, 0) + workers
        if sday:
            daily_shipped[sday] = daily_shipped.get(sday, 0) + qty
        crop_name = str(crops_by_id.get(cid, {}).get("name", cid))
        brief_allocs.append(
            {
                "crop_id": cid,
                "crop_name": crop_name,
                "market_id": alloc.get("market_id"),
                "harvest_day": hday,
                "sale_day": sday,
                "quantity_kg": qty,
                "workers": workers,
                "net_paise": int(alloc.get("net_paise", 0)),
                "net_inr": paise_to_inr_display(int(alloc.get("net_paise", 0))),
            }
        )

    return {
        "plan_id": plan.get("id"),
        "status": plan.get("status"),
        "source": plan.get("source", "demo"),
        "allocation_count": len(brief_allocs),
        "total_quantity_kg": total_kg,
        "revenue_paise": revenue_paise,
        "cost_paise": cost_paise,
        "net_paise": net_paise,
        "revenue_inr": paise_to_inr_display(revenue_paise),
        "cost_inr": paise_to_inr_display(cost_paise),
        "net_inr": paise_to_inr_display(net_paise),
        "peak_workers_per_day": max(daily_workers.values(), default=0),
        "peak_shipped_kg_per_day": max(daily_shipped.values(), default=0),
        "allocations_brief": brief_allocs,
    }


def build_evidence_packet(state: IntelligenceState) -> EvidencePacket:
    """Assemble deterministic, verified evidence from IntelligenceState for explanations."""
    farm = state.get("farm") or {}
    farm_id = str(farm.get("id") or state.get("farm_id") or "unknown-farm")
    farm_name = str(farm.get("name") or farm_id)
    district = str(farm.get("district") or "").strip()
    state_name = str(farm.get("state") or "").strip()
    location = ", ".join(part for part in (district, state_name) if part) or "India"

    as_of = _parse_iso_date(state.get("as_of"), date.today())
    through_raw = state.get("through")
    through = _parse_iso_date(through_raw, as_of) if through_raw else None

    crops = farm.get("crops") or []
    crops_by_id = {str(c.get("id")): c for c in crops if isinstance(c, dict) and c.get("id")}
    crop_windows = [
        {
            "crop_id": str(c.get("id", "")),
            "name": str(c.get("name", c.get("id", ""))),
            "quantity_kg": int(c.get("quantity_kg", 0)),
            "window_start": str(c.get("window_start", "")),
            "window_end": str(c.get("window_end", "")),
            "source": str(c.get("source", "demo")),
        }
        for c in crops
        if isinstance(c, dict)
    ]

    weather_report = state.get("weather_report")
    weather_forecast = state.get("weather_forecast")
    market_report = state.get("market_report")
    markets = state.get("markets")
    plan = state.get("plan")
    prior_plan = state.get("prior_plan")
    simulation = state.get("simulation")
    crisis_event = state.get("crisis_event")

    has_demo = farm.get("source", "demo") == "demo"
    has_fallback = False
    has_stale = False
    provenance_notes: list[str] = []
    assumptions: list[str] = []

    weather_highlights: list[str] = []
    winter_alerts: list[dict[str, Any]] = []
    if isinstance(weather_report, dict):
        prov = weather_report.get("provenance") or {}
        if prov.get("source") == "demo":
            has_demo = True
        if prov.get("is_fallback"):
            has_fallback = True
        if prov.get("is_stale"):
            has_stale = True
        provenance_notes.append(
            f"Weather source: {prov.get('source', 'demo')} ({prov.get('provider', 'unknown')}, freshness={prov.get('freshness', 'demo')})."
        )
        for sig in weather_report.get("winter_signals") or []:
            if isinstance(sig, dict):
                winter_alerts.append(
                    {
                        "scenario": sig.get("scenario"),
                        "day": sig.get("day"),
                        "severity": sig.get("severity"),
                        "observed_value": sig.get("observed_value"),
                    }
                )
        days = weather_report.get("days") or []
        if days:
            min_t = min(float(d["min_temp_c"]) for d in days if isinstance(d, dict) and "min_temp_c" in d)
            rain_days = [d["day"] for d in days if isinstance(d, dict) and float(d.get("rain_mm", 0)) > 0]
            weather_highlights.append(f"Minimum forecast temperature is {min_t:.1f}C across {len(days)} days.")
            if rain_days:
                weather_highlights.append(f"Rain expected on {len(rain_days)} day(s): {', '.join(str(x) for x in rain_days[:3])}.")
    elif isinstance(weather_forecast, dict):
        if weather_forecast.get("source", "demo") == "demo":
            has_demo = True
        days = weather_forecast.get("days") or []
        if days:
            min_t = min(float(d["min_temp_c"]) for d in days if isinstance(d, dict) and "min_temp_c" in d)
            weather_highlights.append(f"Minimum forecast temperature is {min_t:.1f}C across {len(days)} days.")

    market_highlights: list[str] = []
    if isinstance(market_report, dict):
        prov = market_report.get("provenance") or {}
        if prov.get("source") == "demo":
            has_demo = True
        if prov.get("is_fallback"):
            has_fallback = True
        if prov.get("is_stale"):
            has_stale = True
        provenance_notes.append(
            f"Market source: {prov.get('source', 'demo')} ({prov.get('provider', 'unknown')}, freshness={prov.get('freshness', 'demo')})."
        )
        for m in market_report.get("enriched_markets") or []:
            if not isinstance(m, dict):
                continue
            quotes = m.get("quotes") or []
            if quotes:
                top_q = max(quotes, key=lambda q: int(q.get("price_paise_per_kg", 0)))
                market_highlights.append(
                    f"{m.get('name')} ({m.get('freshness', 'demo')}): top observed price "
                    f"{paise_to_inr_display(int(top_q.get('price_paise_per_kg', 0)))}/kg for {top_q.get('crop_id')} "
                    f"on {top_q.get('observation_date', top_q.get('day'))}."
                )
        missing_crops = market_report.get("missing_crop_ids") or []
        if missing_crops:
            market_highlights.append(f"Missing live quotes for: {', '.join(missing_crops)}.")
    elif isinstance(markets, dict):
        market_list = markets.get("markets") or []
        if any(isinstance(m, dict) and m.get("source", "demo") == "demo" for m in market_list):
            has_demo = True
        for m in market_list:
            if isinstance(m, dict):
                market_highlights.append(f"Market {m.get('name')} ({m.get('source', 'demo')}) has {len(m.get('quotes') or [])} quotes.")

    plan_summary = _summarize_plan(plan, crops_by_id)
    prior_plan_summary = _summarize_plan(prior_plan, crops_by_id)
    if plan_summary and plan_summary.get("source") == "demo":
        has_demo = True

    simulation_summary: dict[str, Any] | None = None
    if isinstance(simulation, dict):
        if simulation.get("source", "demo") == "demo":
            has_demo = True
        options = {}
        for opt_key in ("harvest_now", "wait", "store"):
            opt_val = simulation.get(opt_key)
            if isinstance(opt_val, dict) and opt_val.get("status") != "infeasible" and "net_paise" in opt_val:
                net_p = int(opt_val.get("net_paise", 0))
                options[opt_key] = {
                    "revenue_paise": int(opt_val.get("revenue_paise", 0)),
                    "cost_paise": int(opt_val.get("cost_paise", 0)),
                    "net_paise": net_p,
                    "net_inr": paise_to_inr_display(net_p),
                }
        if options:
            best_key = max(options, key=lambda k: options[k]["net_paise"])
            req = simulation.get("request") or {}
            simulation_summary = {
                "crop_id": req.get("crop_id"),
                "market_id": req.get("market_id"),
                "as_of": req.get("as_of"),
                "compare_day": req.get("compare_day"),
                "options": options,
                "best_option": best_key,
                "best_net_paise": options[best_key]["net_paise"],
                "best_net_inr": options[best_key]["net_inr"],
            }

    crisis_summary: dict[str, Any] | None = None
    if isinstance(crisis_event, dict):
        crisis_summary = {
            "kind": crisis_event.get("kind"),
            "day": str(crisis_event.get("day", "")),
            "unavailable_pct": int(crisis_event.get("unavailable_pct", 0)),
            "affected_crop_ids": list(crisis_event.get("affected_crop_ids") or []),
        }

    if has_demo:
        assumptions.append(DEMO_ASSUMPTION_TEXT)
    if has_fallback:
        assumptions.append(FALLBACK_ASSUMPTION_TEXT)
    if has_stale:
        assumptions.append(STALE_ASSUMPTION_TEXT)
    if winter_alerts:
        assumptions.append(WINTER_ASSUMPTION_TEXT)

    return EvidencePacket(
        request_kind=state.get("request_kind", "optimize"),
        farm_id=farm_id,
        farm_name=farm_name,
        location=location,
        as_of=as_of,
        through=through,
        has_demo_data=has_demo,
        has_fallback_data=has_fallback,
        has_stale_data=has_stale,
        plan_summary=plan_summary,
        prior_plan_summary=prior_plan_summary,
        simulation_summary=simulation_summary,
        crisis_summary=crisis_summary,
        weather_highlights=weather_highlights,
        winter_alerts=winter_alerts,
        market_highlights=market_highlights,
        crop_windows=crop_windows,
        provenance_notes=provenance_notes,
        assumptions=assumptions,
    )


def build_deterministic_explanation(evidence: EvidencePacket) -> v1.AIExplanation:
    """Generate a deterministic, evidence-grounded AIExplanation without calling any LLM."""
    reasons: list[str] = []
    assumptions = list(dict.fromkeys(evidence.assumptions))

    if evidence.request_kind == "replan" and evidence.plan_summary and evidence.crisis_summary:
        crisis = evidence.crisis_summary
        plan = evidence.plan_summary
        summary = (
            f"Revised plan after {crisis['kind']} on {crisis['day']} "
            f"({crisis['unavailable_pct']}% capacity reduction) yields estimated net {plan['net_inr']}."
        )
        reasons.append(
            f"Crisis on {crisis['day']} reduces available capacity by {crisis['unavailable_pct']}% "
            f"for {('all crops' if not crisis['affected_crop_ids'] else ', '.join(crisis['affected_crop_ids']))}."
        )
        if evidence.prior_plan_summary:
            delta_paise = plan["net_paise"] - evidence.prior_plan_summary["net_paise"]
            sign = "+" if delta_paise >= 0 else ""
            reasons.append(
                f"Estimated net return changes by {sign}{paise_to_inr_display(delta_paise)} "
                f"compared with the prior plan ({evidence.prior_plan_summary['net_inr']})."
            )
    elif evidence.request_kind == "simulate" and evidence.simulation_summary:
        sim = evidence.simulation_summary
        best_opt = sim["best_option"]
        best_label = best_opt.replace("_", " ")
        now_net = sim["options"].get("harvest_now", {}).get("net_paise")
        summary = f"Option '{best_label}' delivers the highest estimated net return at {sim['best_net_inr']}."
        if now_net is not None and best_opt != "harvest_now":
            diff = sim["best_net_paise"] - now_net
            reasons.append(
                f"{best_label.capitalize()} adds {paise_to_inr_display(diff)} compared with harvesting now "
                f"({sim['options']['harvest_now']['net_inr']})."
            )
        for opt_name, opt_data in sim["options"].items():
            reasons.append(f"{opt_name.replace('_', ' ').capitalize()}: net {opt_data['net_inr']}.")
    elif evidence.plan_summary:
        plan = evidence.plan_summary
        summary = (
            f"Recommended schedule for {evidence.farm_name} harvests {plan['total_quantity_kg']} kg "
            f"across {plan['allocation_count']} allocations for estimated net {plan['net_inr']}."
        )
        reasons.append(
            f"Total revenue {plan['revenue_inr']} minus handling and storage costs {plan['cost_inr']} "
            f"equals net {plan['net_inr']}."
        )
        reasons.append(
            f"Peak daily usage is {plan['peak_workers_per_day']} workers and "
            f"{plan['peak_shipped_kg_per_day']} kg dispatched."
        )
        if evidence.crop_windows:
            shortest = min(
                evidence.crop_windows,
                key=lambda c: (
                    date.fromisoformat(c["window_end"]) - date.fromisoformat(c["window_start"])
                ).days
                if c.get("window_start") and c.get("window_end")
                else 999,
            )
            reasons.append(
                f"Priority window: {shortest['name']} ({shortest['quantity_kg']} kg) closes on {shortest['window_end']}."
            )
    else:
        summary = f"Intelligence summary for {evidence.farm_name} ({evidence.location}) as of {evidence.as_of.isoformat()}."
        reasons.extend(evidence.weather_highlights[:2])
        reasons.extend(evidence.market_highlights[:2])

    for alert in evidence.winter_alerts[:2]:
        reasons.append(
            f"Winter {alert['scenario']} advisory on {alert['day']} ({alert['severity']}): {alert['observed_value']}."
        )

    if not reasons:
        reasons.append(f"Grounded in verified state for {evidence.farm_name} as of {evidence.as_of.isoformat()}.")
    if not assumptions:
        assumptions.append("All financial totals use deterministic integer paise calculations.")

    return v1.AIExplanation(
        summary=_truncate(summary),
        reasons=[_truncate(r) for r in reasons],
        assumptions=[_truncate(a) for a in assumptions],
        generator="rules",
    )


def _extract_verified_numbers(evidence: EvidencePacket) -> set[float]:
    """Collect all numeric values directly supported by EvidencePacket for grounding checks."""
    allowed: set[float] = set()

    def _walk(node: Any, key_hint: str = "") -> None:
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            val = float(node)
            allowed.add(val)
            allowed.add(abs(val))
            if "paise" in key_hint:
                rupees = round(abs(val) / 100.0, 2)
                allowed.add(rupees)
                allowed.add(float(int(rupees)))
            return
        if isinstance(node, str):
            # Allow date components (YYYY, MM, DD) from ISO date strings.
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", node):
                y, m, d = node.split("-")
                allowed.update({float(y), float(m), float(d)})
            return
        if isinstance(node, dict):
            for k, v in node.items():
                _walk(v, str(k))
            return
        if isinstance(node, list):
            for item in node:
                _walk(item, key_hint)

    data = evidence.model_dump(mode="json")
    _walk(data)

    # Also allow net/revenue/cost deltas between prior/current plans or simulation options.
    if evidence.plan_summary and evidence.prior_plan_summary:
        for field in ("net_paise", "revenue_paise", "cost_paise"):
            diff = abs(int(evidence.plan_summary[field]) - int(evidence.prior_plan_summary[field]))
            allowed.update({float(diff), round(diff / 100.0, 2), float(diff // 100)})

    if evidence.simulation_summary:
        nets = [int(v["net_paise"]) for v in evidence.simulation_summary.get("options", {}).values()]
        for a in nets:
            for b in nets:
                diff = abs(a - b)
                allowed.update({float(diff), round(diff / 100.0, 2), float(diff // 100)})

    return allowed


_CURRENCY_OR_QTY_PATTERN = re.compile(
    r"(?:₹|INR\s*|Rs\.?\s*)([0-9][0-9,]*(?:\.[0-9]+)?)|([0-9][0-9,]*(?:\.[0-9]+)?)\s*kg\b",
    flags=re.IGNORECASE,
)


def verify_explanation_grounding(explanation: v1.AIExplanation, evidence: EvidencePacket) -> None:
    """Reject LLM explanations containing unverified currency amounts or kilogram quantities."""
    allowed = _extract_verified_numbers(evidence)
    texts_to_check = [explanation.summary, *explanation.reasons]
    for text in texts_to_check:
        for match in _CURRENCY_OR_QTY_PATTERN.finditer(text):
            raw_num = match.group(1) or match.group(2)
            if not raw_num:
                continue
            val = float(raw_num.replace(",", ""))
            if val not in allowed and round(val, 2) not in allowed:
                raise BedrockResponseError(
                    f"Unverified numerical claim '{match.group(0)}' not supported by evidence."
                )


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


class BedrockExplanationClient:
    """Configurable Amazon Bedrock Converse client for grounded natural-language explanations."""

    def __init__(
        self,
        config: BedrockConfig | None = None,
        *,
        runtime_client: BedrockRuntimeClient | None = None,
    ) -> None:
        self.config = config or BedrockConfig.from_env()
        self._runtime_client = runtime_client

    def _get_runtime_client(self) -> BedrockRuntimeClient:
        if self._runtime_client is not None:
            return self._runtime_client
        if not self.config.enabled:
            raise BedrockUnavailableError("Amazon Bedrock integration is disabled by configuration.")

        try:
            import boto3  # type: ignore[import-not-found]
            from botocore.config import Config as BotoConfig  # type: ignore[import-not-found]
        except ImportError as exc:
            raise BedrockUnavailableError("boto3 is not installed in this environment.") from exc

        try:
            boto_cfg = BotoConfig(
                connect_timeout=self.config.timeout_seconds,
                read_timeout=self.config.timeout_seconds,
                retries={"total_max_attempts": self.config.max_retries + 1, "mode": "standard"},
            )
            self._runtime_client = boto3.client(
                "bedrock-runtime",
                region_name=self.config.region_name,
                config=boto_cfg,
            )
            return self._runtime_client
        except Exception as exc:  # noqa: BLE001 - wrap any boto3 session/credential init errors
            raise BedrockUnavailableError(f"Failed to initialize Bedrock runtime client: {exc}") from exc

    def _call_mantle(self, system_prompt: str, user_prompt: str) -> str:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        base_url = os.getenv("OPENAI_BASE_URL", "").strip().rstrip("/")
        if not api_key or not base_url:
            raise BedrockUnavailableError("OPENAI_API_KEY or OPENAI_BASE_URL is not configured for Bedrock Mantle.")
        try:
            import httpx
        except ImportError as exc:
            raise BedrockUnavailableError("httpx is not installed for Bedrock Mantle.") from exc

        try:
            response = httpx.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": self.config.model_id,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": self.config.temperature,
                    "reasoning_effort": "low",
                    "max_tokens": max(self.config.max_tokens, 900),
                },
                timeout=self.config.timeout_seconds,
            )
            response.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            raise BedrockUnavailableError(f"Bedrock Mantle call failed: {exc}") from exc

        try:
            msg = response.json()["choices"][0]["message"]
            raw_text = msg.get("content") or ""
            if not str(raw_text).strip():
                raise ValueError("Empty content in Mantle response")
            return str(raw_text)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise BedrockResponseError(f"Malformed Bedrock Mantle response envelope: {exc}") from exc

    def generate_explanation(self, evidence: EvidencePacket) -> v1.AIExplanation:
        """Request a grounded AIExplanation from Bedrock and strictly validate the response."""
        system_prompt = (
            "You are HarvestClock's agricultural decision-support explainer. "
            "Explain only the verified facts in the JSON evidence packet. "
            "Never invent prices, weather figures, financial totals, dates, or allocations. "
            "Only cite currency amounts or kg quantities that appear in the JSON evidence packet. "
            "Return ONLY a JSON object with keys: summary (string), reasons (non-empty list of strings), "
            "assumptions (list of strings). Preserve demo or fallback disclosures if present."
        )
        user_prompt = (
            "Explain the following verified HarvestClock evidence packet in concise farmer-friendly language:\n"
            + json.dumps(evidence.model_dump(mode="json"), ensure_ascii=False)
        )

        if self._runtime_client is None and os.getenv("OPENAI_API_KEY", "").strip() and os.getenv("OPENAI_BASE_URL", "").strip():
            if not self.config.enabled:
                raise BedrockUnavailableError("Amazon Bedrock integration is disabled by configuration.")
            raw_text = self._call_mantle(system_prompt, user_prompt)
        else:
            client = self._get_runtime_client()
            try:
                response = client.converse(
                    modelId=self.config.model_id,
                    system=[{"text": system_prompt}],
                    messages=[{"role": "user", "content": [{"text": user_prompt}]}],
                    inferenceConfig={
                        "maxTokens": self.config.max_tokens,
                        "temperature": self.config.temperature,
                    },
                )
            except Exception as exc:  # noqa: BLE001 - wrap boto3/network/timeout errors
                raise BedrockUnavailableError(f"Bedrock converse call failed: {exc}") from exc

            try:
                content_blocks = response["output"]["message"]["content"]
                raw_text = next(block["text"] for block in content_blocks if isinstance(block, dict) and "text" in block)
            except (KeyError, TypeError, StopIteration) as exc:
                raise BedrockResponseError(f"Malformed Bedrock Converse response envelope: {exc}") from exc

        try:
            parsed = json.loads(_strip_json_fences(str(raw_text)))
        except ValueError as exc:
            raise BedrockResponseError(f"Bedrock output is not valid JSON: {exc}") from exc

        if not isinstance(parsed, dict):
            raise BedrockResponseError("Bedrock JSON output must be an object.")

        assumptions = list(parsed.get("assumptions") or [])
        for required_disclosure in evidence.assumptions:
            if required_disclosure not in assumptions:
                assumptions.append(required_disclosure)

        try:
            explanation = v1.AIExplanation(
                summary=parsed.get("summary", ""),
                reasons=parsed.get("reasons", []),
                assumptions=assumptions,
                generator="bedrock",
            )
        except ValidationError as exc:
            raise BedrockResponseError(f"Bedrock explanation failed AIExplanation validation: {exc}") from exc

        verify_explanation_grounding(explanation, evidence)
        return explanation


class IntelligenceAdvisor:
    """Coordinates evidence assembly, optional Bedrock generation, and deterministic fallback."""

    def __init__(self, bedrock_client: BedrockExplanationClient | None = None) -> None:
        self._bedrock = bedrock_client or BedrockExplanationClient()

    def explain(self, state: IntelligenceState) -> AdvisorResult:
        """Produce a validated AIExplanation from IntelligenceState with deterministic fallback."""
        evidence = build_evidence_packet(state)
        warnings: list[str] = list(state.get("warnings") or [])

        should_attempt_bedrock = self._bedrock.config.enabled or self._bedrock._runtime_client is not None
        if not should_attempt_bedrock:
            explanation = build_deterministic_explanation(evidence)
            return AdvisorResult(
                explanation=explanation,
                evidence=evidence,
                used_fallback=False,
                bedrock_attempted=False,
                warnings=warnings,
            )

        try:
            explanation = self._bedrock.generate_explanation(evidence)
            return AdvisorResult(
                explanation=explanation,
                evidence=evidence,
                used_fallback=False,
                bedrock_attempted=True,
                warnings=warnings,
            )
        except (BedrockUnavailableError, BedrockResponseError) as exc:
            warnings.append(f"Bedrock explanation unavailable ({exc}); using deterministic rule-based explanation.")
            fallback_explanation = build_deterministic_explanation(evidence)
            return AdvisorResult(
                explanation=fallback_explanation,
                evidence=evidence,
                used_fallback=True,
                bedrock_attempted=True,
                warnings=warnings,
                error=str(exc),
            )
