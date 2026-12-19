"""Internal workspace routes for farm-scoped Waste Journal entries."""
from fastapi import APIRouter, Depends, HTTPException

from ..database.errors import Conflict, NotFound
from .auth import authorized_repository
from ..database.repository import FarmRepository
from ..intelligence.market import MarketDataError
from ..models.v1 import Markets
from ..models.v1 import Id
from ..models.waste import (
    WasteConditionUpdate, WasteEntry, WasteEntryInput, WasteOutcomeUpdate, WasteSplitActuals, WasteSplitPlan,
)

router = APIRouter(prefix="/farms/{farm_id}/waste", include_in_schema=False)


@router.get("/market-quotes")
def live_market_quotes(farm_id: Id, repo: FarmRepository = Depends(authorized_repository)) -> Markets:
    from .integrations import current_intelligence
    from .runtime import IntegratedIntelligence, get_market_provider

    try:
        farm = repo.get_farm(farm_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    intelligence = current_intelligence()
    if not isinstance(intelligence, IntegratedIntelligence):
        raise HTTPException(503, "AGMARKNET is unavailable on this backend.")
    if not (get_market_provider().config.api_key or "").strip():
        raise HTTPException(503, "AGMARKNET is not configured on this backend.")
    try:
        report = intelligence.get_market_report(farm, force_live=True, allow_market_fallback=False)
    except MarketDataError as exc:
        raise HTTPException(503, "AGMARKNET could not return market observations. Try again or enter a buyer offer.") from exc
    if report.provenance.source != "live":
        raise HTTPException(503, "No live AGMARKNET observations were returned.")
    return report.markets


@router.get("")
def list_entries(farm_id: Id, repo: FarmRepository = Depends(authorized_repository)) -> list[WasteEntry]:
    try:
        return repo.list_waste(farm_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("", status_code=201)
def create_entry(farm_id: Id, body: WasteEntryInput, repo: FarmRepository = Depends(authorized_repository)) -> WasteEntry:
    try:
        return repo.create_waste(farm_id, body)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.put("/{entry_id}/outcome")
def update_outcome(
    farm_id: Id, entry_id: Id, body: WasteOutcomeUpdate, repo: FarmRepository = Depends(authorized_repository)
) -> WasteEntry:
    try:
        return repo.update_waste(farm_id, entry_id, body)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.put("/{entry_id}/split")
def save_split(farm_id: Id, entry_id: Id, body: WasteSplitPlan,
               repo: FarmRepository = Depends(authorized_repository)) -> WasteEntry:
    return _update_split(farm_id, entry_id, body, repo)


@router.put("/{entry_id}/split/actuals")
def confirm_split(farm_id: Id, entry_id: Id, body: WasteSplitActuals,
                  repo: FarmRepository = Depends(authorized_repository)) -> WasteEntry:
    return _update_split(farm_id, entry_id, body, repo)


def _update_split(farm_id: str, entry_id: str, body: WasteSplitPlan | WasteSplitActuals,
                  repo: FarmRepository) -> WasteEntry:
    try:
        return repo.update_waste(farm_id, entry_id, body)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.put("/{entry_id}/condition")
def update_condition(
    farm_id: Id, entry_id: Id, body: WasteConditionUpdate, repo: FarmRepository = Depends(authorized_repository)
) -> WasteEntry:
    try:
        return repo.update_waste(farm_id, entry_id, body)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/{entry_id}/advice")
def explain_entry(farm_id: Id, entry_id: Id, repo: FarmRepository = Depends(authorized_repository)) -> dict[str, str]:
    from ..intelligence.waste_advice import summarize_waste

    try:
        entry = repo.get_waste(farm_id, entry_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    return summarize_waste(entry)
