"""Persistence operations shared by the API, optimizer and intelligence modules."""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone

from pydantic import BaseModel

from ..models import v1 as dto
from ..models.waste import (
    WasteConditionUpdate, WasteEntry, WasteEntryInput, WasteOutcomeUpdate,
    WasteSplit, WasteSplitActuals, WasteSplitPlan,
)
from ..observability import log_event
from .errors import Conflict, NotFound
from .store import RecordStore


def dumps(model: BaseModel) -> str:
    return json.dumps(model.model_dump(mode="json"), separators=(",", ":"), sort_keys=True)


def dump(data: dict) -> str:
    return json.dumps(data, separators=(",", ":"), sort_keys=True)


def simulation_key(request: dto.SimulateRequest) -> str:
    return "|".join(
        [
            request.farm_id,
            request.crop_id,
            request.market_id,
            request.as_of.isoformat(),
            request.compare_day.isoformat(),
            str(request.expected_price_paise_per_kg),
            str(request.transportation_cost_paise_per_kg),
            str(request.storage_cost_paise_per_kg_night),
            str(request.weather_loss_pct),
            str(request.labour_availability),
            *([str(request.scenario_quantity_kg)] if request.scenario_quantity_kg else []),
        ]
    )


class FarmRepository:
    def __init__(self, store: RecordStore, *, owner_id: str | None = None):
        self.store = store
        self.owner_id = owner_id

    def _farm_profile(self, farm_id: str) -> dict:
        raw = self.store.get("farm", farm_id, farm_id)
        if raw is None:
            raise NotFound(f"Farm {farm_id} was not found")
        profile = json.loads(raw)
        if self.owner_id is not None and profile.get("owner_id") != self.owner_id:
            raise NotFound(f"Farm {farm_id} was not found")
        return profile

    def list_owned_farms(self) -> list[dto.Farm]:
        if self.owner_id is None:
            raise ValueError("An owner is required")
        farms = []
        for _, farm_id, _ in self.store.list("owned_farm", self.owner_id):
            try:
                farms.append(self.get_farm(farm_id))
            except NotFound:
                continue
        return sorted(farms, key=lambda farm: (farm.name.casefold(), farm.id))

    def list_waste(self, farm_id: str) -> list[WasteEntry]:
        self.get_farm(farm_id)
        entries = [WasteEntry.model_validate_json(raw) for _, _, raw in self.store.list("waste", farm_id)]
        return sorted(entries, key=lambda entry: (entry.recorded_on, entry.id), reverse=True)

    def create_waste(self, farm_id: str, body: WasteEntryInput) -> WasteEntry:
        self.get_farm(farm_id)
        entry = WasteEntry(id=str(uuid.uuid4()), farm_id=farm_id, **body.model_dump())
        self.store.put("waste", farm_id, entry.id, dumps(entry), 0, overwrite=False)
        return entry

    def get_waste(self, farm_id: str, entry_id: str) -> WasteEntry:
        self.get_farm(farm_id)
        raw = self.store.get("waste", farm_id, entry_id)
        if raw is None:
            raise NotFound("Waste entry was not found for this farm")
        return WasteEntry.model_validate_json(raw)

    def update_waste(
        self, farm_id: str, entry_id: str,
        update: WasteOutcomeUpdate | WasteConditionUpdate | WasteSplitPlan | WasteSplitActuals,
    ) -> WasteEntry:
        with self.store.transaction():
            entry = self.get_waste(farm_id, entry_id)
            values = update.model_dump()
            if isinstance(update, WasteOutcomeUpdate) and entry.split is not None:
                raise Conflict("Record actual quantities against the saved split.")
            if isinstance(update, WasteSplitPlan):
                actuals = entry.split or WasteSplitActuals(sold_kg=0, composted_kg=0)
                planned_grams = round(update.sale_kg * 1000) + round(update.compost_kg * 1000)
                if entry.outcome not in {"undecided", "exploring"} or entry.condition != "no_known_concerns":
                    raise Conflict("A split requires an open batch with a checked condition.")
                if not 0 < planned_grams <= round(entry.quantity_kg * 1000):
                    raise Conflict("The split must fit within the recorded batch.")
                if update.sale_kg < actuals.sold_kg or update.compost_kg < actuals.composted_kg:
                    raise Conflict("Planned quantities cannot be smaller than confirmed quantities.")
                if update.compost_kg and entry.category not in {"leaves", "stems", "fruit_vegetable_scraps"}:
                    if entry.category != "unsold_produce" or not update.compost_confirmed:
                        raise Conflict("Confirm suitable vegetable scraps before saving a compost portion.")
                values = {"split": WasteSplit(**values, sold_kg=actuals.sold_kg, composted_kg=actuals.composted_kg),
                          "outcome": "exploring"}
            if isinstance(update, WasteSplitActuals):
                split = entry.split
                if split is None:
                    raise Conflict("Save a split before recording actual quantities.")
                if update.sold_kg > split.sale_kg or update.composted_kg > split.compost_kg:
                    raise Conflict("Confirmed quantities cannot exceed their planned portions.")
                values = {"split": split.model_copy(update=values)}
            entry = entry.model_copy(update=values)
            self.store.put("waste", farm_id, entry.id, dumps(entry), 0, overwrite=True)
        return entry

    def create_farm(self, body: dto.FarmInput) -> dto.Farm:
        farm = dto.Farm(id=str(uuid.uuid4()), crops=[], **body.model_dump())
        return self.insert_farm(farm)

    def insert_farm(self, farm: dto.Farm) -> dto.Farm:
        with self.store.transaction():
            profile = farm.model_dump(mode="json", exclude={"crops", "resources"})
            if self.owner_id is not None:
                profile["owner_id"] = self.owner_id
                self.store.put("owned_farm", self.owner_id, farm.id, "{}", 0, overwrite=False)
            else:
                self.store.put("farm", farm.id, farm.id, dump(profile), 0, overwrite=False)
            self.store.put(
                "resource",
                farm.id,
                "resource",
                dump(farm.resources.model_dump(mode="json")),
                0,
                overwrite=True,
            )
            for index, crop in enumerate(farm.crops):
                self.store.put("crop", farm.id, crop.id, dumps(crop), index, overwrite=False)
            if self.owner_id is not None:
                self.store.put("farm", farm.id, farm.id, dump(profile), 0, overwrite=False)
        log_event("farm.created", farm_id=farm.id, source=farm.source, crops=len(farm.crops))
        return farm

    def get_farm(self, farm_id: str) -> dto.Farm:
        data = self._farm_profile(farm_id)
        data.pop("owner_id", None)
        resource = self.store.get("resource", farm_id, "resource")
        if resource is None:
            raise NotFound(f"Resources for farm {farm_id} were not found")
        crops = [
            dto.Crop.model_validate_json(payload)
            for _, _, payload in self.store.list("crop", farm_id)
        ]
        data["resources"] = json.loads(resource)
        data["crops"] = [crop.model_dump(mode="json") for crop in crops]
        return dto.Farm.model_validate(data)

    def add_crop(self, farm_id: str, body: dto.CropInput) -> dto.Crop:
        with self.store.transaction():
            rows = self._crop_rows(farm_id)
            self._reject_duplicate_name(rows, body.name, None)
            crop = dto.Crop(id=str(uuid.uuid4()), **body.model_dump())
            position = rows[-1][0] + 1 if rows else 0
            self.store.put("crop", farm_id, crop.id, dumps(crop), position, overwrite=False)
        log_event("crop.created", farm_id=farm_id, crop_id=crop.id, source=crop.source)
        return crop

    def replace_crop(self, farm_id: str, crop_id: str, body: dto.CropInput) -> dto.Crop:
        with self.store.transaction():
            rows = self._crop_rows(farm_id)
            current = next((row for row in rows if row[1] == crop_id), None)
            if current is None:
                raise NotFound(f"Crop {crop_id} was not found")
            self._reject_duplicate_name(rows, body.name, crop_id)
            crop = dto.Crop(id=crop_id, **body.model_dump())
            self.store.put("crop", farm_id, crop_id, dumps(crop), current[0], overwrite=True)
        log_event("crop.replaced", farm_id=farm_id, crop_id=crop_id)
        return crop

    def delete_crop(self, farm_id: str, crop_id: str) -> dto.Farm:
        with self.store.transaction():
            self._crop_rows(farm_id)
            if not self.store.delete("crop", farm_id, crop_id):
                raise NotFound(f"Crop {crop_id} was not found")
        log_event("crop.deleted", farm_id=farm_id, crop_id=crop_id)
        return self.get_farm(farm_id)

    def get_resources(self, farm_id: str) -> dto.Resource:
        self.get_farm(farm_id)
        payload = self.store.get("resource", farm_id, "resource")
        if payload is None:
            raise NotFound(f"Resources for farm {farm_id} were not found")
        return dto.Resource.model_validate_json(payload)

    def replace_resources(self, farm_id: str, body: dto.Resource) -> dto.Resource:
        with self.store.transaction():
            self.get_farm(farm_id)
            self.store.put("resource", farm_id, "resource", dump(body.model_dump(mode="json")), 0, overwrite=True)
        log_event(
            "resources.replaced",
            farm_id=farm_id,
            workers=body.workers,
            storage_kg=body.storage.capacity_kg,
        )
        return body

    def get_markets(self, farm_id: str) -> dto.Markets:
        self.get_farm(farm_id)
        meta = self.store.get("markets_meta", farm_id, "meta")
        if meta is None:
            raise NotFound(f"Markets for farm {farm_id} were not found")
        markets = [
            dto.Market.model_validate_json(payload)
            for _, _, payload in self.store.list("market", farm_id)
        ]
        if not markets:
            raise NotFound(f"Markets for farm {farm_id} were not found")
        return dto.Markets(
            farm_id=farm_id,
            as_of=date.fromisoformat(json.loads(meta)["as_of"]),
            markets=markets,
        )

    def insert_markets(self, markets: dto.Markets) -> dto.Markets:
        with self.store.transaction():
            self.get_farm(markets.farm_id)
            if self.store.get("markets_meta", markets.farm_id, "meta") is not None:
                raise Conflict(f"Markets for farm {markets.farm_id} already exist")
            self._write_markets(markets)
        log_event("markets.created", farm_id=markets.farm_id, markets=len(markets.markets))
        return markets

    def replace_markets(self, markets: dto.Markets) -> dto.Markets:
        """Intelligence modules call this when a labelled or live snapshot should replace stored quotes."""
        with self.store.transaction():
            self.get_farm(markets.farm_id)
            for _, entity_id, _ in self.store.list("market", markets.farm_id):
                self.store.delete("market", markets.farm_id, entity_id)
            self._write_markets(markets)
        log_event("markets.replaced", farm_id=markets.farm_id, markets=len(markets.markets))
        return markets

    def get_plan(self, plan_id: str) -> dto.HarvestPlan:
        found = self.store.find("plan", plan_id)
        if found is None:
            raise NotFound(f"Plan {plan_id} was not found")
        if self.owner_id is not None:
            self._farm_profile(found[0])
        return dto.HarvestPlan.model_validate_json(found[1])

    def insert_plan(self, plan: dto.HarvestPlan) -> dto.HarvestPlan:
        self.get_farm(plan.farm_id)
        if self.store.find("plan", plan.id) is not None:
            raise Conflict(f"Plan {plan.id} already exists")
        with self.store.transaction():
            self.store.put("plan", plan.farm_id, plan.id, dumps(plan), 0, overwrite=False)
        log_event("plan.created", plan_id=plan.id, farm_id=plan.farm_id, status=plan.status, source=plan.source)
        return plan

    def approve_plan(self, plan_id: str, farm_id: str) -> dto.HarvestPlan:
        plan = self.get_plan(plan_id)
        if plan.farm_id != farm_id:
            raise Conflict("Plan belongs to another farm")
        if plan.status == "approved":
            return plan
        approved = plan.model_copy(update={"status": "approved"})
        with self.store.transaction():
            self.store.put("plan", plan.farm_id, plan.id, dumps(approved), 0, overwrite=True)
            meta_raw = self.store.get("plan_meta", plan.farm_id, plan.id)
            if meta_raw is not None:
                meta = json.loads(meta_raw)
                meta["status"] = "approved"
                meta["is_farmer_saved"] = True
                meta["plan"] = approved.model_dump(mode="json")
                self.store.put("plan_meta", plan.farm_id, plan.id, dump(meta), 0, overwrite=True)
        log_event("plan.approved", plan_id=plan.id, farm_id=farm_id)
        return approved

    def delete_plan(self, plan_id: str, farm_id: str) -> dict:
        plan = self.get_plan(plan_id)
        if plan.farm_id != farm_id:
            raise Conflict("Plan belongs to another farm")
        with self.store.transaction():
            self.store.delete("plan", farm_id, plan_id)
            self.store.delete("plan_meta", farm_id, plan_id)
        log_event("plan.deleted", plan_id=plan_id, farm_id=farm_id)
        return {"deleted": True, "plan_id": plan_id}

    def save_plan_record(self, record: dict) -> dict:
        farm_id = str(record["farm_id"])
        plan_id = str(record["plan_id"])
        self._farm_profile(farm_id)
        with self.store.transaction():
            self.store.put("plan_meta", farm_id, plan_id, dump(record), 0, overwrite=False)
        return record

    def _synthesize_plan_record(self, plan: dto.HarvestPlan, farm: dto.Farm) -> dict:
        days = sorted({a.harvest_day for a in plan.allocations} | {a.sale_day for a in plan.allocations})
        as_of = days[0].isoformat() if days else ""
        through = days[-1].isoformat() if days else ""
        return {
            "plan_id": plan.id,
            "farm_id": plan.farm_id,
            "name": f"Plan {plan.id}",
            "created_at": datetime.now(timezone.utc).isoformat() if plan.source != "demo" else "2026-12-17T00:00:00+00:00",
            "as_of": as_of,
            "through": through,
            "status": plan.status,
            "source": plan.source,
            "is_farmer_saved": plan.source != "demo",
            "strategy": "custom",
            "input_fingerprint": "",
            "output_fingerprint": "",
            "crop_count": len(farm.crops),
            "crops": [c.model_dump(mode="json") for c in farm.crops],
            "resources": farm.resources.model_dump(mode="json"),
            "operating_budget_paise": farm.resources.operating_budget_paise,
            "totals": plan.totals.model_dump(mode="json"),
            "plan": plan.model_dump(mode="json"),
            "explanation": {
                "summary": "Saved harvest plan.",
                "reasons": [f"Plan {plan.id} has {len(plan.allocations)} scheduled allocation(s)."],
                "assumptions": [],
                "generator": "demo" if plan.source == "demo" else "rules",
            },
            "warnings": [],
        }

    def get_plan_record(self, plan_id: str, farm_id: str | None = None) -> dict:
        plan = self.get_plan(plan_id)
        if farm_id is not None and plan.farm_id != farm_id:
            raise Conflict("Plan belongs to another farm")
        meta_raw = self.store.get("plan_meta", plan.farm_id, plan.id)
        if meta_raw is not None:
            record = json.loads(meta_raw)
            record["status"] = plan.status
            record["plan"] = plan.model_dump(mode="json")
            return record
        farm = self.get_farm(plan.farm_id)
        return self._synthesize_plan_record(plan, farm)

    def list_plan_records(self, farm_id: str, *, include_demo_seed: bool = False) -> list[dict]:
        farm = self.get_farm(farm_id)
        by_id: dict[str, dict] = {}
        for _, entity_id, payload in self.store.list("plan_meta", farm_id):
            record = json.loads(payload)
            record.setdefault("is_farmer_saved", True)
            by_id[entity_id] = record
        for _, entity_id, payload in self.store.list("plan", farm_id):
            plan = dto.HarvestPlan.model_validate_json(payload)
            if entity_id in by_id:
                by_id[entity_id]["status"] = plan.status
                by_id[entity_id]["plan"] = plan.model_dump(mode="json")
            elif include_demo_seed or plan.source != "demo":
                by_id[entity_id] = self._synthesize_plan_record(plan, farm)
        records = [
            r for r in by_id.values()
            if include_demo_seed or r.get("is_farmer_saved", True)
        ]
        records.sort(key=lambda r: (str(r.get("created_at", "")), str(r.get("plan_id", ""))), reverse=True)
        return records

    def find_equivalent_plan_record(
        self,
        farm_id: str,
        input_fingerprint: str,
        output_fingerprint: str,
    ) -> dict | None:
        if not input_fingerprint or not output_fingerprint:
            return None
        for record in self.list_plan_records(farm_id, include_demo_seed=False):
            if (
                record.get("input_fingerprint") == input_fingerprint
                and record.get("output_fingerprint") == output_fingerprint
            ):
                return record
        return None

    def get_simulation(self, request: dto.SimulateRequest) -> dto.Simulation:
        self._farm_profile(request.farm_id)
        found = self.store.find("simulation", simulation_key(request))
        if found is None:
            raise NotFound("Simulation was not found")
        payload = json.loads(found[1])
        for strategy in ("harvest_now", "wait", "store"):
            payload[strategy].setdefault("status", "feasible")
        return dto.Simulation.model_validate(payload)

    def insert_simulation(self, simulation: dto.Simulation, *, replace: bool = False) -> dto.Simulation:
        self._farm_profile(simulation.request.farm_id)
        key = simulation_key(simulation.request)
        found = None if replace else self.store.find("simulation", key)
        if found is not None:
            stored = self.get_simulation(simulation.request)
            if stored == simulation:
                return stored
            raise Conflict("A different simulation is already stored for this request")
        with self.store.transaction():
            self.store.put(
                "simulation",
                simulation.request.farm_id,
                key,
                dumps(simulation),
                0,
                overwrite=replace,
            )
        log_event("simulation.created", farm_id=simulation.request.farm_id, source=simulation.source)
        return simulation

    def wipe_farm(self, farm_id: str) -> None:
        with self.store.transaction():
            self.store.delete_farm(farm_id)

    def _crop_rows(self, farm_id: str) -> list[tuple[int, str, str]]:
        self._farm_profile(farm_id)
        return self.store.list("crop", farm_id)

    def _reject_duplicate_name(
        self,
        rows: list[tuple[int, str, str]],
        name: str,
        allowed_id: str | None,
    ) -> None:
        for _, entity_id, payload in rows:
            if entity_id == allowed_id:
                continue
            existing = dto.Crop.model_validate_json(payload)
            if existing.name.casefold() == name.casefold():
                raise Conflict("A crop with this name already exists")

    def _write_markets(self, markets: dto.Markets) -> None:
        self.store.put(
            "markets_meta",
            markets.farm_id,
            "meta",
            dump({"as_of": markets.as_of.isoformat()}),
            0,
            overwrite=True,
        )
        seen: set[str] = set()
        for index, market in enumerate(markets.markets):
            if market.id in seen:
                raise Conflict(f"Market {market.id} is duplicated")
            seen.add(market.id)
            self.store.put("market", markets.farm_id, market.id, dumps(market), index, overwrite=True)
