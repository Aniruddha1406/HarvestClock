"""Runtime integration wiring for HarvestClock weather, market, and optimizer modules."""
from __future__ import annotations

import os
import uuid
from collections import deque
from datetime import date

from fastapi import HTTPException

from ..database.errors import Conflict
from ..intelligence.advisor import IntelligenceAdvisor
from ..intelligence.market import (
    AgmarknetConfig,
    AgmarknetMarketProvider,
    FixtureMarketProvider,
    MarketDataError,
    MarketReport,
    _slugify_market_id,
)
from ..intelligence.state import create_initial_state, now_ist
from ..intelligence.weather import (
    DEMO_REFERENCE_AS_OF,
    WeatherProviderError,
    WeatherReport,
    WeatherService,
)
from ..models import v1 as dto
from ..optimizer.profit import Tariff
from ..optimizer.scheduler import SolverResult, solve
from ..optimizer.simulator import SimulationAssumptions, simulate as run_lot_simulation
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

    def get_market_report(self, farm: dto.Farm, *, as_of: date | None = None) -> MarketReport:
        if farm.source == "demo":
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
            allow_fallback=False,
        )
        return _remap_market_report_crops(report, slug_to_crop_ids)

    def explain(self, farm_id: str, message: str, language: str) -> dto.AIExplanation:
        del farm_id, message, language
        raise HTTPException(501, "Contract only")


def _build_allocations(
    result: SolverResult,
    markets: dto.Markets,
) -> list[dto.Allocation]:
    """Convert daily CP-SAT SolverResult into v1 Allocation rows with exact paise totals."""
    assert result.amounts_paise is not None
    quote_prices: dict[tuple[str, str, date], int] = {
        (m.id, q.crop_id, q.day): q.price_paise_per_kg
        for m in markets.markets
        for q in m.quotes
    }
    batches: dict[str, deque[list[object]]] = {}
    raw_rows: list[dict[str, object]] = []

    for day_entry in result.schedule:
        for cid, qty in day_entry.harvested_kg.items():
            if qty > 0:
                workers_used = max(1, day_entry.workers.get(cid, 1))
                batches.setdefault(cid, deque()).append([day_entry.day, qty, workers_used])

        for market_id, crop_sales in day_entry.sales_kg.items():
            for cid, sold_qty in crop_sales.items():
                remaining = sold_qty
                while remaining > 0:
                    queue = batches.get(cid)
                    if not queue:
                        raise Conflict(f"Schedule inconsistency: sold {cid} without prior harvest.")
                    batch = queue[0]
                    harvest_day = batch[0]
                    avail_qty = int(batch[1])  # type: ignore[arg-type]
                    avail_workers = int(batch[2])  # type: ignore[arg-type]
                    take_qty = min(remaining, avail_qty)
                    if take_qty == avail_qty:
                        workers_alloc = max(1, avail_workers)
                        queue.popleft()
                    else:
                        workers_alloc = max(1, min(avail_workers - 1 if avail_workers > 1 else 1, round(avail_workers * take_qty / avail_qty)))
                        batch[1] = avail_qty - take_qty
                        batch[2] = max(1, avail_workers - workers_alloc)
                    price = quote_prices[(market_id, cid, day_entry.day)]
                    raw_rows.append(
                        {
                            "crop_id": cid,
                            "market_id": market_id,
                            "harvest_day": harvest_day,
                            "sale_day": day_entry.day,
                            "quantity_kg": take_qty,
                            "workers": workers_alloc,
                            "revenue_paise": take_qty * price,
                        }
                    )
                    remaining -= take_qty

    if not raw_rows:
        return []

    total_cost = result.amounts_paise["cost"]
    total_qty = sum(int(r["quantity_kg"]) for r in raw_rows)  # type: ignore[arg-type]
    allocated_cost = 0
    allocations: list[dto.Allocation] = []

    for idx, row in enumerate(raw_rows):
        qty = int(row["quantity_kg"])  # type: ignore[arg-type]
        rev = int(row["revenue_paise"])  # type: ignore[arg-type]
        if idx == len(raw_rows) - 1:
            cost = total_cost - allocated_cost
        else:
            cost = (total_cost * qty) // total_qty if total_qty > 0 else 0
            allocated_cost += cost
        allocations.append(
            dto.Allocation(
                crop_id=str(row["crop_id"]),
                market_id=str(row["market_id"]),
                harvest_day=row["harvest_day"],  # type: ignore[arg-type]
                sale_day=row["sale_day"],  # type: ignore[arg-type]
                quantity_kg=qty,
                workers=int(row["workers"]),  # type: ignore[arg-type]
                revenue_paise=rev,
                cost_paise=cost,
                net_paise=rev - cost,
            )
        )
    return allocations


class IntegratedOptimizer:
    """Connects CP-SAT optimizer, simulator, weather/market context, and advisor explanations."""

    def __init__(self, intelligence: IntegratedIntelligence | None = None) -> None:
        self._intelligence = intelligence or IntegratedIntelligence()
        self._advisor = IntelligenceAdvisor()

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

        warnings: list[str] = []
        weather_report = self._optional_weather_report(farm, as_of=request.as_of, warnings=warnings)
        tariff = self._weather_tariff(farm, weather_report)

        solver_result = solve(farm, markets, request, tariff=tariff)
        if solver_result.status not in ("optimal", "feasible") or solver_result.amounts_paise is None:
            raise Conflict(
                f"Optimization {solver_result.status}: no feasible harvest plan for the given constraints and market quotes."
            )

        allocations = _build_allocations(solver_result, markets)
        totals = dto.Returns(
            revenue_paise=solver_result.amounts_paise["revenue"],
            cost_paise=solver_result.amounts_paise["cost"],
            net_paise=solver_result.amounts_paise["net"],
        )
        plan = dto.HarvestPlan(
            id=str(uuid.uuid4()),
            farm_id=farm.id,
            status="draft",
            allocations=allocations,
            totals=totals,
            source=farm.source,
        )

        if market_report is not None:
            warnings.extend(market_report.provenance.warnings)
        if weather_report is not None:
            warnings.extend(weather_report.provenance.warnings)

        state = create_initial_state(
            request_kind="optimize",
            farm=farm,
            as_of=request.as_of,
            through=request.through,
            weather_forecast=weather_report.forecast if weather_report else None,
            weather_report=weather_report,
            markets=markets,
            market_report=market_report,
            plan=plan,
        )
        state["warnings"] = warnings
        advisor_result = self._advisor.explain(state)
        explanation = advisor_result.explanation
        if farm.source == "demo":
            explanation = explanation.model_copy(update={"generator": "demo"})

        return dto.OptimizationResult(
            plan=plan,
            explanation=explanation,
            warnings=advisor_result.warnings,
        )

    def simulate(
        self,
        request: dto.SimulateRequest,
        farm: dto.Farm,
        markets: dto.Markets,
        *,
        market_report: MarketReport | None = None,
    ) -> dto.Simulation:
        crop = next((c for c in farm.crops if c.id == request.crop_id), None)
        if crop is None:
            raise HTTPException(422, f"Cannot simulate: unknown crop_id '{request.crop_id}' for farm '{farm.id}'.")
        market = next((m for m in markets.markets if m.id == request.market_id), None)
        if market is None:
            raise HTTPException(422, f"Cannot simulate: unknown market_id '{request.market_id}' for farm '{farm.id}'.")

        missing_days = [
            day.isoformat()
            for day in (request.as_of, request.compare_day)
            if not any(q.crop_id == request.crop_id and q.day == day for q in market.quotes)
        ]
        if missing_days:
            raise HTTPException(
                422,
                f"Cannot simulate: missing market quotes for crop '{request.crop_id}' in market '{request.market_id}' on {', '.join(missing_days)}.",
            )

        warnings: list[str] = []
        weather_report = self._optional_weather_report(farm, as_of=request.as_of, warnings=warnings)
        tariff = self._weather_tariff(farm, weather_report)
        if request.transportation_cost_paise_per_kg is not None:
            tariff = tariff.model_copy(
                update={"transport_paise_per_kg": request.transportation_cost_paise_per_kg}
            )
        if request.weather_loss_pct is not None:
            yield_losses = dict(tariff.weather_yield_loss_pct)
            yield_losses[(request.crop_id, request.as_of)] = request.weather_loss_pct
            tariff = tariff.model_copy(update={"weather_yield_loss_pct": yield_losses})

        assumptions = SimulationAssumptions(
            prices_by_day={
                day: request.expected_price_paise_per_kg
                for day in {request.as_of, request.compare_day}
            }
            if request.expected_price_paise_per_kg is not None
            else {},
            workers=request.labour_availability,
            storage_paise_per_kg_night=request.storage_cost_paise_per_kg_night,
        )

        results = run_lot_simulation(
            farm,
            markets,
            request,
            tariff=tariff,
            assumptions=assumptions,
        )
        infeasible = [name for name, res in results.items() if res.amounts_paise is None]
        if infeasible:
            raise Conflict(
                f"Simulation infeasible for scenario(s): {', '.join(infeasible)}."
            )

        def _to_returns(res: SolverResult) -> dto.Returns:
            assert res.amounts_paise is not None
            return dto.Returns(
                revenue_paise=res.amounts_paise["revenue"],
                cost_paise=res.amounts_paise["cost"],
                net_paise=res.amounts_paise["net"],
            )

        harvest_now = _to_returns(results["harvest_now"])
        wait = _to_returns(results["wait"])
        store = _to_returns(results["store"])

        draft_sim = dto.Simulation(
            request=request,
            harvest_now=harvest_now,
            wait=wait,
            store=store,
            explanation=dto.AIExplanation(
                summary="Pending explanation",
                reasons=["Computing simulation comparison."],
                assumptions=[],
                generator="demo" if farm.source == "demo" else "rules",
            ),
            source=farm.source,
        )
        state = create_initial_state(
            request_kind="simulate",
            farm=farm,
            as_of=request.as_of,
            through=request.compare_day,
            weather_forecast=weather_report.forecast if weather_report else None,
            weather_report=weather_report,
            markets=markets,
            market_report=market_report,
            simulation=draft_sim,
        )
        state["warnings"] = warnings
        advisor_result = self._advisor.explain(state)
        explanation = advisor_result.explanation
        if farm.source == "demo":
            explanation = explanation.model_copy(update={"generator": "demo"})

        return draft_sim.model_copy(update={"explanation": explanation})

    def replan(
        self,
        request: dto.ReplanRequest,
        farm: dto.Farm,
        markets: dto.Markets,
        current: dto.HarvestPlan,
    ) -> dto.OptimizationResult:
        del current
        event = request.event
        pct = event.unavailable_pct

        daily_resource_limits: dict[date, dict[str, int]] = {}
        harvest_limits: dict[tuple[str, date], int] = {}
        if event.kind == "worker_shortage":
            daily_resource_limits[event.day] = {
                "workers": farm.resources.workers * (100 - pct) // 100
            }
        elif event.kind == "truck_loss":
            daily_resource_limits[event.day] = {
                "truck_kg_per_day": farm.resources.truck_kg_per_day * (100 - pct) // 100
            }
        elif event.kind == "storage_loss":
            daily_resource_limits[event.day] = {
                "storage_capacity_kg": farm.resources.storage.capacity_kg * (100 - pct) // 100
            }

        if event.kind in {"frost", "heavy_rain"}:
            crop_ids = set(event.affected_crop_ids) or {crop.id for crop in farm.crops}
            unknown_crop_ids = crop_ids - {crop.id for crop in farm.crops}
            if unknown_crop_ids:
                raise HTTPException(
                    422,
                    f"Crisis event references unknown crops: {', '.join(sorted(unknown_crop_ids))}.",
                )
            harvest_limits.update(
                {
                    (crop_id, event.day): next(
                        crop.quantity_kg for crop in farm.crops if crop.id == crop_id
                    )
                    * (100 - pct)
                    // 100
                    for crop_id in crop_ids
                }
            )

        warnings: list[str] = []
        weather_report = self._optional_weather_report(farm, as_of=request.as_of, warnings=warnings)
        tariff = self._weather_tariff(farm, weather_report)

        solver_result = solve(
            farm,
            markets,
            request,
            tariff=tariff,
            daily_resource_limits=daily_resource_limits,
            harvest_limits=harvest_limits,
        )
        if solver_result.status not in ("optimal", "feasible") or solver_result.amounts_paise is None:
            raise Conflict(
                f"Replanning {solver_result.status}: no feasible harvest plan after {event.kind} on {event.day.isoformat()}."
            )

        allocations = _build_allocations(solver_result, markets)
        totals = dto.Returns(
            revenue_paise=solver_result.amounts_paise["revenue"],
            cost_paise=solver_result.amounts_paise["cost"],
            net_paise=solver_result.amounts_paise["net"],
        )
        plan = dto.HarvestPlan(
            id=str(uuid.uuid4()),
            farm_id=farm.id,
            status="draft",
            allocations=allocations,
            totals=totals,
            source=farm.source,
        )
        return dto.OptimizationResult(
            plan=plan,
            explanation=dto.AIExplanation(
                generator="demo" if farm.source == "demo" else "rules",
                summary=f"Replanned after {event.kind} on {event.day.isoformat()}.",
                reasons=[f"Crisis unavailable capacity: {pct}%."],
                assumptions=[],
            ),
            warnings=[*warnings, *solver_result.conflicts],
        )


def register_default_integrations() -> None:
    intelligence = IntegratedIntelligence()
    register_intelligence(intelligence)
    register_optimizer(IntegratedOptimizer(intelligence))
