"""CRUD, validation, restart persistence and the DynamoDB record layout."""
import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.database.errors import Conflict, NotFound
from backend.app.database.factory import get_repository, reset_repository
from backend.app.database.repository import FarmRepository
from backend.app.database.seed import restore_demo
from backend.app.database.store import DynamoStore
from backend.app.main import app
from backend.app.models import v1 as dto

ROOT = Path(__file__).resolve().parents[1] / "contracts" / "fixtures"
CLIENT = TestClient(app)


pytestmark = pytest.mark.usefixtures("internal_repository_http")


@pytest.fixture(autouse=True)
def start_app():
    with CLIENT:
        yield


def fixture(name, part="response"):
    return json.loads((ROOT / f"{name}.{part}.json").read_text(encoding="utf-8"))


def farm_body():
    return fixture("create_farm", "request")


def crop_body(**updates):
    body = fixture("add_crop", "request")
    body.update(updates)
    return body


@pytest.fixture(autouse=True)
def demo_farm():
    restore_demo(get_repository())
    yield


def test_health_and_seeded_demo_farm():
    health = CLIENT.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "version": "v1"}
    allowed = CLIENT.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"

    farm = CLIENT.get("/api/v1/farms/wb-01")
    assert farm.status_code == 200
    body = farm.json()
    assert body["source"] == "demo"
    assert body["resources"]["storage"]["capacity_kg"] == 800
    assert sum(crop["quantity_kg"] for crop in body["crops"]) == 4900
    assert [crop["id"] for crop in body["crops"]] == [
        "potato", "strawberry", "cauliflower", "green-peas", "carrot", "tomato",
    ]


def test_create_get_and_missing_farm():
    created = CLIENT.post("/api/v1/farms", json=farm_body())
    assert created.status_code == 201
    farm_id = created.json()["id"]
    uuid.UUID(farm_id)
    assert created.json()["crops"] == []
    assert CLIENT.get(f"/api/v1/farms/{farm_id}").json()["name"] == "Hooghly Demo Farm"
    missing = CLIENT.get("/api/v1/farms/missing-farm")
    assert missing.status_code == 404
    assert missing.json()["detail"]


def test_crop_crud_duplicate_name_and_restart():
    created = CLIENT.post("/api/v1/farms", json=farm_body()).json()
    farm_id = created["id"]
    added = CLIENT.post(f"/api/v1/farms/{farm_id}/crops", json=crop_body(name="Mint"))
    assert added.status_code == 201
    crop_id = added.json()["id"]
    uuid.UUID(crop_id)
    assert CLIENT.post(f"/api/v1/farms/{farm_id}/crops", json=crop_body(name="mint")).status_code == 409

    replaced = CLIENT.put(
        f"/api/v1/farms/{farm_id}/crops/{crop_id}",
        json=crop_body(name="Mint", quantity_kg=12),
    )
    assert replaced.status_code == 200
    assert replaced.json() == {**crop_body(name="Mint", quantity_kg=12), "id": crop_id}

    reset_repository()
    persisted = get_repository().get_farm(farm_id)
    assert persisted.crops[0].quantity_kg == 12

    removed = CLIENT.delete(f"/api/v1/farms/{farm_id}/crops/{crop_id}")
    assert removed.status_code == 200
    assert removed.json()["crops"] == []
    assert CLIENT.delete(f"/api/v1/farms/{farm_id}/crops/{crop_id}").status_code == 404
    get_repository().wipe_farm(farm_id)


def test_storage_and_resource_replacement():
    resources = fixture("get_resources")
    resources["storage"]["capacity_kg"] = 250
    resources["workers"] = 3
    updated = CLIENT.put("/api/v1/farms/wb-01/resources", json=resources)
    assert updated.status_code == 200
    assert updated.json()["storage"]["capacity_kg"] == 250
    assert CLIENT.get("/api/v1/farms/wb-01/resources").json()["workers"] == 3


def test_reject_invalid_quantities_dates_and_resources():
    assert CLIENT.post("/api/v1/farms/wb-01/crops", json=crop_body(quantity_kg=-1)).status_code == 422
    assert CLIENT.post("/api/v1/farms/wb-01/crops", json=crop_body(window_start="2026-13-40")).status_code == 422
    assert CLIENT.post("/api/v1/farms/wb-01/crops", json=crop_body(window_end="2026-12-01")).status_code == 422
    resources = fixture("get_resources")
    resources["storage"]["capacity_kg"] = -5
    assert CLIENT.put("/api/v1/farms/wb-01/resources", json=resources).status_code == 422
    resources = fixture("get_resources")
    resources["truck_kg_per_day"] = 1.5
    assert CLIENT.put("/api/v1/farms/wb-01/resources", json=resources).status_code == 422
    body = farm_body()
    body["timezone"] = "UTC"
    assert CLIENT.post("/api/v1/farms", json=body).status_code == 422
    body = farm_body()
    body["latitude"] = 120
    assert CLIENT.post("/api/v1/farms", json=body).status_code == 422


def test_plan_and_simulation_interfaces():
    repo = get_repository()
    plan = repo.get_plan("plan-1")
    assert plan.status == "draft"
    approved = repo.approve_plan("plan-1", "wb-01")
    assert approved.status == "approved"
    assert repo.approve_plan("plan-1", "wb-01") == approved
    with pytest.raises(Conflict):
        repo.insert_plan(plan)
    with pytest.raises(Conflict):
        repo.approve_plan("plan-1", "other-farm")
    with pytest.raises(NotFound):
        repo.get_plan("missing-plan")

    request = dto.SimulateRequest.model_validate(fixture("simulate", "request"))
    stored = repo.get_simulation(request)
    assert stored.source == "demo"
    assert repo.insert_simulation(stored) == stored
    changed = stored.model_copy(deep=True)
    changed.harvest_now.net_paise += 1
    changed.harvest_now.revenue_paise += 1
    with pytest.raises(Conflict):
        repo.insert_simulation(changed)


class MemoryTable:
    def __init__(self):
        self.items = {}

    def put(self, item, overwrite):
        key = (item["pk"], item["sk"])
        if not overwrite and key in self.items:
            raise Conflict(f"{item['kind']} {item['entity_id']} already exists")
        self.items[key] = dict(item)

    def get(self, pk, sk):
        found = self.items.get((pk, sk))
        return None if found is None else dict(found)

    def delete(self, pk, sk):
        self.items.pop((pk, sk), None)

    def query_pk(self, pk):
        return [dict(item) for (item_pk, _), item in self.items.items() if item_pk == pk]

    def scan_farm(self, farm_id):
        return [dict(item) for item in self.items.values() if item["farm_id"] == farm_id]


def test_dynamodb_layout_matches_sqlite_demo():
    dynamo = FarmRepository(DynamoStore(MemoryTable()))
    restore_demo(dynamo)
    assert dynamo.get_farm("wb-01") == get_repository().get_farm("wb-01")
    assert dynamo.get_markets("wb-01") == get_repository().get_markets("wb-01")
    assert dynamo.get_plan("plan-1") == get_repository().get_plan("plan-1")
    added = dynamo.add_crop("wb-01", dto.CropInput.model_validate(crop_body(name="Mint")))
    assert dynamo.get_farm("wb-01").crops[-1] == added
    with pytest.raises(Conflict):
        dynamo.add_crop("wb-01", dto.CropInput.model_validate(crop_body(name="Mint")))
    dynamo.delete_crop("wb-01", added.id)
    assert "Mint" not in {crop.name for crop in dynamo.get_farm("wb-01").crops}
