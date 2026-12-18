"""Runtime integration wiring for HarvestClock weather, market, and optimizer modules."""
from __future__ import annotations

import os
from datetime import date

from fastapi import HTTPException

from ..database.errors import Conflict
from ..intelligence.market import (
    AgmarknetConfig,
    AgmarknetMarketProvider,
    FixtureMarketProvider,
    MarketDataError,
    MarketReport,
    _slugify_market_id,
)
from ..intelligence.state import now_ist
from ..intelligence.weather import (
    DEMO_REFERENCE_AS_OF,
    WeatherProviderError,
    WeatherReport,
    WeatherService,
)
from ..models import v1 as dto
from ..optimizer.profit import Tariff
from .integrations import register_intelligence, register_optimizer
from .optimizer_adapter import OptimizerService

_weather_service: WeatherService | None = None
_market_provider: AgmarknetMarketProvider | None = None
_using_custom_market_provider = False


def get_weather_service() -> WeatherService:
    global _weather_service
    if _weather_service is None:
        _weather_service = WeatherService()
    return _weather_service


def set_weather_service(service: WeatherService | None) -> None:
    global _weather_service
    _weather_service = service


def get_market_provider() -> AgmarknetMarketProvider:
    global _market_provider
    if _market_provider is None:
        _market_provider = AgmarknetMarketProvider()
    elif not _using_custom_market_provider:
        # Refresh credentials from environment so runtime/test env changes take effect without losing cache.
        env_cfg = AgmarknetConfig.from_env()
        if (
            _market_provider.config.api_key != env_cfg.api_key
            or _market_provider.config.resource_id != env_cfg.resource_id
        ):
            _market_provider.config.api_key = env_cfg.api_key
            _market_provider.config.resource_id = env_cfg.resource_id
            _market_provider.clear_cache()
    return _market_provider


def set_market_provider(provider: AgmarknetMarketProvider | None) -> None:
    global _market_provider, _using_custom_market_provider
    _market_provider = provider
    _using_custom_market_provider = provider is not None


def _crop_slug_mapping(farm: dto.Farm, aliases: dict[str, str]) -> tuple[list[str] | None, dict[str, list[str]]]:
    """Map canonical AGMARKNET commodity slugs back to the farm's crop IDs."""
    if not farm.crops:
        return None, {}
    normalized_aliases = {k.strip().lower(): v for k, v in aliases.items()}
    slug_to_crop_ids: dict[str, list[str]] = {}
    requested_slugs: set[str] = set()
    for crop in farm.crops:
        name_key = crop.name.strip().lower()
        slug = normalized_aliases.get(name_key, _slugify_market_id(crop.name))
        slug_to_crop_ids.setdefault(slug, []).append(crop.id)
        requested_slugs.add(slug)
        if crop.id != slug:
            slug_to_crop_ids.setdefault(crop.id, []).append(crop.id)
            requested_slugs.add(crop.id)
    return sorted(requested_slugs), slug_to_crop_ids


def _remap_market_report_crops(report: MarketReport, slug_to_crop_ids: dict[str, list[str]]) -> MarketReport:
    """Remap canonical commodity slugs in a MarketReport to the farm's actual crop IDs."""
    if not slug_to_crop_ids:
        return report

    remapped_markets: list[dto.Market] = []
    for market in report.markets.markets:
        new_quotes: list[dto.Quote] = []
        for quote in market.quotes:
            target_ids = slug_to_crop_ids.get(quote.crop_id, [quote.crop_id])
            for target_id in target_ids:
                new_quotes.append(quote.model_copy(update={"crop_id": target_id}))
        remapped_markets.append(market.model_copy(update={"quotes": new_quotes}))

    remapped_missing: list[str] = []
    for slug in report.missing_crop_ids:
        for target_id in slug_to_crop_ids.get(slug, [slug]):
            if target_id not in remapped_missing:
                remapped_missing.append(target_id)

    updated_v1 = report.markets.model_copy(update={"markets": remapped_markets})
    return report.model_copy(update={"markets": updated_v1, "missing_crop_ids": remapped_missing})


class IntegratedIntelligence:
    """Connects WeatherService and AgmarknetMarketProvider to the FastAPI layer."""

    def get_weather_report(self, farm: dto.Farm, *, as_of: date | None = None) -> WeatherReport:
        service = get_weather_service()
        if farm.source == "demo":
            return service.get_weather(
                farm_id=farm.id,
                latitude=farm.latitude,
                longitude=farm.longitude,
                as_of=as_of or DEMO_REFERENCE_AS_OF,
                timezone_name=farm.timezone,
                use_live=False,
                allow_fallback=False,
            )
        return service.get_weather(
            farm_id=farm.id,
            latitude=farm.latitude,
            longitude=farm.longitude,
            as_of=as_of or now_ist().date(),
            timezone_name=farm.timezone,
            use_live=True,
            allow_fallback=False,
        )

    def forecast(self, farm: dto.Farm) -> dto.WeatherForecast:
        return self.get_weather_report(farm).forecast

    def get_market_report(
        self,
        farm: dto.Farm,
        *,
        as_of: date | None = None,
        force_live: bool = False,
    ) -> MarketReport:
        if farm.source == "demo" and not force_live:
            crop_ids = [c.id for c in farm.crops] or None
            return FixtureMarketProvider().get_markets(
                farm_id=farm.id,
                as_of=as_of or DEMO_REFERENCE_AS_OF,
                state=farm.state,
                district=farm.district,
                crop_ids=crop_ids,
                is_fallback=False,
            )

        provider = get_market_provider()
        requested_slugs, slug_to_crop_ids = _crop_slug_mapping(farm, provider.config.commodity_aliases)
        report = provider.get_markets(
            farm_id=farm.id,
            as_of=as_of or now_ist().date(),
            state=farm.state,
            district=farm.district,
            crop_ids=requested_slugs,
            use_live=True,
            allow_fallback=force_live,
        )
        return _remap_market_report_crops(report, slug_to_crop_ids)

    def get_advisories(
        self,
        farm: dto.Farm,
        *,
        latitude: float | None = None,
        longitude: float | None = None,
    ):
        from ..intelligence.advisory import build_farm_advisories

        weather: WeatherReport | None = None
        try:
            if latitude is not None and longitude is not None:
                weather = get_weather_service().get_weather(
                    farm_id=farm.id,
                    latitude=latitude,
                    longitude=longitude,
                    as_of=now_ist().date(),
                    timezone_name=farm.timezone,
                    use_live=True,
                    allow_fallback=False,
                )
            else:
                weather = self.get_weather_report(farm)
        except WeatherProviderError:
            weather = None
        return build_farm_advisories(farm, weather)

    def chat_with_farm(self, farm: dto.Farm, message: str, language: str) -> dto.AIExplanation:
        from ..intelligence.advisory import answer_farm_question

        weather: WeatherReport | None = None
        try:
            weather = self.get_weather_report(farm)
        except WeatherProviderError:
            weather = None

        markets: dto.Markets | None = None
        try:
            markets = self.get_market_report(farm, force_live=True).markets
        except MarketDataError:
            markets = None

        return answer_farm_question(farm, message, language, weather=weather, markets=markets)

    def explain(self, farm_id: str, message: str, language: str) -> dto.AIExplanation:
        del farm_id, message, language
        raise HTTPException(501, "Assistant chat requires farm context.")


class IntegratedOptimizer:
    """Connects CP-SAT optimizer, simulator, weather/market context, and advisor explanations."""

    def __init__(self, intelligence: IntegratedIntelligence | None = None) -> None:
        self._intelligence = intelligence or IntegratedIntelligence()

    def _optional_weather_report(self, farm: dto.Farm, *, as_of: date, warnings: list[str]) -> WeatherReport | None:
        try:
            return self._intelligence.get_weather_report(farm, as_of=as_of)
        except WeatherProviderError as exc:
            warnings.append(
                f"Live weather unavailable ({exc}); proceeding with explicit zero-weather-penalty assumption."
            )
            return None

    def _weather_tariff(self, farm: dto.Farm, weather_report: WeatherReport | None) -> Tariff:
        if weather_report is None:
            return Tariff()
        penalties: dict[tuple[str, date], int] = {}
        for day in weather_report.days:
            if day.frost_risk_pct >= 40:
                for crop in farm.crops:
                    penalties[(crop.id, day.day)] = 100
        return Tariff(weather_paise_per_harvested_kg=penalties)

    def optimize(
        self,
        request: dto.OptimizeRequest,
        farm: dto.Farm,
        markets: dto.Markets,
        *,
        market_report: MarketReport | None = None,
    ) -> dto.OptimizationResult:
        if not farm.crops:
            raise HTTPException(422, "Cannot optimize: farm has no crops configured.")
        if not markets.markets:
            raise HTTPException(422, "Cannot optimize: no market observations are available.")

        markets, projected = OptimizerService.planning_market_scenario(farm, markets, request)
        horizon_quotes = [
            q
            for m in markets.markets
            for q in m.quotes
            if request.as_of <= q.day <= request.through
        ]
        if not horizon_quotes:
            raise HTTPException(
                422,
                f"Cannot optimize: no market quotes available between {request.as_of.isoformat()} and {request.through.isoformat()}.",
            )

        from ..intelligence.workflow import PlanningWorkflow
        workflow = PlanningWorkflow(os.getenv("HARVESTCLOCK_WORKFLOW_DB", "data/planning.sqlite"), self._intelligence)
        try:
            state = workflow.start(farm, request, "Generate harvest plan", markets=markets, market_report=market_report)
        finally:
            workflow.db.close()
        if state["validation"]:
            raise Conflict("; ".join(state["validation"]))
        out = state["optimization"]
        provider = state["provider"]
        warnings = list(market_report.provenance.warnings) if market_report else []
        if projected:
            warnings.append("Future dates without quotes use the latest known price and daily demand as planning assumptions.")
        if provider == "template":
            warnings.append(f"Explanation provider unavailable ({state['evidence'].get('provider_error')}). Using verified plan facts.")
        plan = dto.HarvestPlan(id=state["thread_id"], farm_id=farm.id, status="draft", source=farm.source,
            allocations=out["allocations"], totals=dto.Returns(revenue_paise=out["revenue"],
            cost_paise=out["cost"], net_paise=out["net"]))
        return dto.OptimizationResult(plan=plan, explanation=dto.AIExplanation(
            generator="bedrock" if provider.startswith("Bedrock") else "rules",
            summary=state["narrative"], reasons=[f"Solver status: {out['status']}."],
            assumptions=[f"Explanation provider: {provider}."]), warnings=warnings)

    def resume_approval(self, plan_id: str, farm_id: str) -> None:
        from ..intelligence.workflow import PlanningWorkflow
        workflow = PlanningWorkflow(os.getenv("HARVESTCLOCK_WORKFLOW_DB", "data/planning.sqlite"), self._intelligence)
        try:
            checkpoint = workflow.graph.get_state({"configurable": {"thread_id": plan_id}})
            if checkpoint.next == ("human",):
                if checkpoint.values["farm"]["id"] != farm_id:
                    raise Conflict("Approval thread belongs to another farm")
                workflow.resume(plan_id, True)
        finally:
            workflow.db.close()

    def simulate(
        self,
        request: dto.SimulateRequest,
        farm: dto.Farm,
        markets: dto.Markets,
        *,
        market_report: MarketReport | None = None,
    ) -> dto.Simulation:
        warnings: list[str] = []
        weather = self._optional_weather_report(farm, as_of=request.as_of, warnings=warnings)
        if weather is not None:
            warnings.extend(weather.provenance.warnings)
        if market_report is not None:
            warnings.extend(market_report.provenance.warnings)
        result = OptimizerService().simulate(request, farm, markets, tariff=self._weather_tariff(farm, weather))
        result.explanation.assumptions.extend(warning[:2000] for warning in warnings)
        return result

    def replan(
        self,
        request: dto.ReplanRequest,
        farm: dto.Farm,
        markets: dto.Markets,
        current: dto.HarvestPlan,
    ) -> dto.OptimizationResult:
        return OptimizerService().replan(request, farm, markets, current)


def register_default_integrations() -> None:
    intelligence = IntegratedIntelligence()
    register_intelligence(intelligence)
    register_optimizer(IntegratedOptimizer(intelligence))
