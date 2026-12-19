import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


pytestmark = pytest.mark.usefixtures("internal_repository_http")


def test_waste_journal_persists_without_changing_farm_inventory():
    path = "/api/v1/farms/wb-01/waste"
    with TestClient(app) as client:
        before = client.get("/api/v1/farms/wb-01").json()
        entry = {"material": "Potato stems", "category": "stems", "quantity_kg": 12.345,
                 "recorded_on": "2026-12-18", "condition": "unknown", "notes": ""}
        assert client.post(path, json=entry).status_code == 422
        assert client.post(path, json={**entry, "outcome": "undecided", "quantity_kg": 0}).status_code == 422
        assert client.post(path, json={**entry, "outcome": "undecided", "quantity_kg": 1.2345}).status_code == 422
        created = client.post(path, json={**entry, "outcome": "undecided"})
        assert created.status_code == 201
        saved = created.json()
        assert saved["outcome"] == "undecided"
        assert saved["quantity_kg"] == 12.345
        assert saved["farm_id"] == "wb-01"
        outcome_path = path + "/" + saved["id"] + "/outcome"
        assert client.put(outcome_path, json={"outcome": "reused"}).status_code == 200
        persisted = next(row for row in client.get(path).json() if row["id"] == saved["id"])
        assert persisted == {**saved, "outcome": "reused"}
        condition_path = path + "/" + saved["id"] + "/condition"
        details = {"condition": "no_known_concerns", "notes": "Checked after harvest"}
        assert client.put(condition_path, json={"condition": "unsafe value"}).status_code == 422
        assert client.put(condition_path, json=details).json() == {**persisted, **details}
        assert next(row for row in client.get(path).json() if row["id"] == saved["id"]) == {**persisted, **details}
        assert client.get("/api/v1/farms/wb-01").json() == before
        assert client.get("/api/v1/farms/missing/waste").status_code == 404


def test_waste_advice_uses_bedrock_only_to_rank_verified_steps(monkeypatch):
    from backend.app.intelligence import waste_advice
    from backend.app.intelligence.providers import BedrockLLM
    from backend.app.models.waste import WasteEntry

    model = BedrockLLM()
    calls = []
    def choose(facts, statements):
        calls.append(facts)
        assert len(statements) == 2
        return 1

    monkeypatch.setattr(model, "choose", choose)
    monkeypatch.setattr(waste_advice, "configured_provider", lambda: model)
    entry = WasteEntry(id="test", farm_id="wb-01", material="Cauliflower", category="unsold_produce",
                       quantity_kg=5, recorded_on="2026-12-18", condition="no_known_concerns",
                       outcome="undecided", notes="Private notes")
    result = waste_advice.summarize_waste(entry)
    assert result["provider"] == "bedrock"
    assert result["summary"].startswith("Confirm that the batch")
    assert calls == [{"category": "unsold_produce", "condition": "no_known_concerns", "outcome": "undecided"}]
    concern = entry.model_copy(update={"condition": "concern"})
    assert "Keep this batch separate" in waste_advice.summarize_waste(concern)["summary"]
    assert len(calls) == 1
    monkeypatch.setattr(model, "choose", lambda *_: 99)
    assert waste_advice.summarize_waste(entry)["provider"] == "rules"


def test_saved_split_and_actuals_stay_separate():
    path = "/api/v1/farms/wb-01/waste"
    with TestClient(app) as client:
        farm = client.get("/api/v1/farms/wb-01").json()
        entry = client.post(path, json={"material": "Tomato", "category": "unsold_produce", "quantity_kg": 10,
                                       "recorded_on": "2026-12-19", "condition": "no_known_concerns",
                                       "outcome": "exploring"}).json()
        record = path + "/" + entry["id"]
        plan = {"sale_kg": 4, "compost_kg": 5, "compost_confirmed": True}
        assert client.put(record + "/split", json={**plan, "sale_kg": 6}).status_code == 409
        assert client.put(record + "/split", json={**plan, "compost_confirmed": False}).status_code == 409
        saved = client.put(record + "/split", json=plan)
        assert saved.status_code == 200
        assert saved.json()["split"] == {**plan, "sold_kg": 0, "composted_kg": 0}
        assert client.put(record + "/outcome", json={"outcome": "reused"}).status_code == 409
        actual = record + "/split/actuals"
        assert client.put(actual, json={"sold_kg": 5, "composted_kg": 0}).status_code == 409
        assert client.put(actual, json={"sold_kg": 4, "composted_kg": 2.125}).status_code == 200
        assert client.put(record + "/split", json={**plan, "sale_kg": 3}).status_code == 409
        reloaded = next(row for row in client.get(path).json() if row["id"] == entry["id"])
        assert reloaded["split"] == {**plan, "sold_kg": 4, "composted_kg": 2.125}
        assert reloaded["quantity_kg"] == 10
        assert client.get("/api/v1/farms/wb-01").json() == farm


def test_waste_market_route_discloses_missing_key_and_disallows_fallback(monkeypatch):
    from types import SimpleNamespace

    from backend.app.api.runtime import IntegratedIntelligence
    from backend.app.intelligence.market import MarketDataError

    monkeypatch.delenv("DATA_GOV_IN_API_KEY", raising=False)
    monkeypatch.delenv("AGMARKNET_API_KEY", raising=False)
    path = "/api/v1/farms/wb-01/waste/market-quotes"
    with TestClient(app) as client:
        unavailable = client.get(path)
        assert unavailable.status_code == 503
        assert "not configured" in unavailable.json()["detail"]
        monkeypatch.setenv("DATA_GOV_IN_API_KEY", "test-value")
        def unavailable_report(self, farm, **flags):
            assert farm.id == "wb-01"
            assert flags == {"force_live": True, "allow_market_fallback": False}
            raise MarketDataError("Simulated outage")
        monkeypatch.setattr(IntegratedIntelligence, "get_market_report", unavailable_report)
        assert client.get(path).status_code == 503
        monkeypatch.setattr(IntegratedIntelligence, "get_market_report",
                            lambda *_args, **_flags: SimpleNamespace(provenance=SimpleNamespace(source="demo")))
        assert client.get(path).status_code == 503
