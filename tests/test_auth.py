"""Authentication and private farm authorization through the HTTP entry points."""
import json
import secrets
from pathlib import Path

import jwt
from fastapi.testclient import TestClient

from backend.app.database.factory import get_repository, reset_repository
from backend.app.main import app

AUTH = "/api/v1/auth"
ORIGIN = "http://localhost:5173"
CSRF = {"Origin": ORIGIN, "X-HarvestClock-CSRF": "1"}
FIXTURES = Path(__file__).resolve().parents[1] / "contracts" / "fixtures"


def fixture(name):
    return json.loads((FIXTURES / f"{name}.request.json").read_text())


def bearer(body):
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_authenticated_farm_and_session_lifecycle(tmp_path, monkeypatch):
    secret = secrets.token_urlsafe(48)
    monkeypatch.setenv("JWT_SIGNING_SECRET", secret)
    monkeypatch.setenv("JWT_ISSUER", "harvestclock")
    monkeypatch.setenv("JWT_AUDIENCE", "harvestclock-web")
    monkeypatch.setenv("JWT_ACCESS_SECONDS", "600")
    monkeypatch.setenv("AUTH_COOKIE_SAMESITE", "lax")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    monkeypatch.setenv("HARVESTCLOCK_SQLITE_PATH", str(tmp_path / "auth.sqlite"))
    reset_repository()
    credentials = {"email": "farmer@example.com", "password": "local-test-password"}
    try:
        with TestClient(app, base_url="https://testserver") as owner, TestClient(
            app, base_url="https://testserver"
        ) as other:
            assert owner.get("/api/v1/farms/wb-01").status_code == 401
            denied = owner.post(AUTH + "/register", json=credentials, headers={**CSRF, "Origin": "https://other.example"})
            assert denied.status_code == 403
            result = owner.post(AUTH + "/register", json=credentials, headers=CSRF)
            assert result.status_code == 201
            cookie = result.headers["set-cookie"]
            assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/api/v1/auth"))
            assert "password" not in result.text
            assert owner.post(AUTH + "/logout", headers=CSRF).status_code == 200
            assert owner.post(AUTH + "/login", json={**credentials, "password": "wrong"}, headers=CSRF).status_code == 401
            logged_in = owner.post(AUTH + "/login", json=credentials, headers=CSRF)
            assert logged_in.status_code == 200
            owner_auth = bearer(logged_in.json())
            assert owner.get(AUTH + "/me", headers=owner_auth).json() == result.json()["user"]

            created = owner.post("/api/v1/farms", json=fixture("create_farm"), headers=owner_auth)
            assert created.status_code == 201
            farm = created.json()
            path = f"/api/v1/farms/{farm['id']}"
            assert "owner_id" not in farm
            assert owner.get(path, headers=owner_auth).json() == farm
            assert owner.get("/api/v1/farms", headers=owner_auth).json() == [farm]
            assert owner.get("/api/v1/farms/wb-01", headers=owner_auth).status_code == 404
            assert get_repository().get_farm("wb-01").source == "demo"

            stranger = other.post(AUTH + "/register", json={**credentials, "email": "another@example.com"}, headers=CSRF)
            other_auth = bearer(stranger.json())
            assert other.get("/api/v1/farms", headers=other_auth).json() == []
            for suffix in ("", "/resources", "/waste"):
                assert other.get(path + suffix, headers=other_auth).status_code == 404
            assert other.post(path + "/crops", json=fixture("add_crop"), headers=other_auth).status_code == 404
            for operation in ("simulate", "optimize"):
                body = {**fixture(operation), "farm_id": farm["id"]}
                assert other.post("/api/v1/" + operation, json=body, headers=other_auth).status_code == 404
            template = get_repository().get_plan("plan-1")
            plan = template.model_copy(update={"id": "private-plan", "farm_id": farm["id"]})
            get_repository().insert_plan(plan)
            for url in ("/api/v1/plans/private-plan", "/api/plans/private-plan"):
                assert owner.get(url, headers=owner_auth).status_code == 200
                assert other.get(url, headers=other_auth).status_code == 404

            claims = jwt.decode(logged_in.json()["access_token"], secret, algorithms=["HS256"], audience="harvestclock-web")
            for override in ({"exp": 1}, {"iss": "other"}, {"aud": "other"}):
                invalid = jwt.encode({**claims, **override}, secret, algorithm="HS256")
                assert owner.get(path, headers=bearer({"access_token": invalid})).status_code == 401

            original_cookie = owner.cookies.get("__Secure-harvestclock_refresh")
            assert owner.post(AUTH + "/refresh", headers={"Origin": ORIGIN}).status_code == 403
            refreshed = owner.post(AUTH + "/refresh", headers=CSRF)
            assert refreshed.status_code == 200
            rotated_cookie = owner.cookies.get("__Secure-harvestclock_refresh")
            assert rotated_cookie != original_cookie
            renewed_auth = bearer(refreshed.json())
            assert owner.get(path, headers=renewed_auth).status_code == 200
            assert owner.post(AUTH + "/logout", headers=CSRF).status_code == 200
            owner.cookies.set("__Secure-harvestclock_refresh", rotated_cookie)
            assert owner.post(AUTH + "/refresh", headers=CSRF).status_code == 401
            assert owner.get(path, headers=renewed_auth).status_code == 401
            owner.cookies.clear()
            owner.post(AUTH + "/login", json=credentials, headers=CSRF).raise_for_status()
            original_cookie = owner.cookies.get("__Secure-harvestclock_refresh")
            refreshed = owner.post(AUTH + "/refresh", headers=CSRF)
            with TestClient(app, base_url="https://testserver") as replay:
                replay.cookies.set("__Secure-harvestclock_refresh", original_cookie)
                assert replay.post(AUTH + "/refresh", headers=CSRF).status_code == 401
            assert owner.get(path, headers=bearer(refreshed.json())).status_code == 401
    finally:
        reset_repository()


def test_dynamo_refresh_writes_are_conditional():
    from unittest.mock import Mock

    from botocore.exceptions import ClientError

    from backend.app.database.accounts import Accounts
    from backend.app.database.store import BotoKeyValue, DynamoStore

    table = Mock()
    store = DynamoStore(BotoKeyValue(table))
    accounts = Accounts(store)
    accounts.create_user("farmer@example.com", "owner", "stored-password-hash")
    user_write = table.put_item.call_args.kwargs
    assert user_write["Item"]["pk"] == "AUTH#user#farmer@example.com"
    assert "attribute_not_exists" in user_write["ConditionExpression"]

    assert accounts.change_session("session-id", "original", {"digest": "next"})
    update = table.update_item.call_args.kwargs
    assert update["Key"] == {"pk": "AUTH#session#session-id", "sk": "SESSION"}
    assert update["ConditionExpression"] == "#payload = :expected"
    assert update["ExpressionAttributeValues"][":expected"] == "original"
    table.update_item.side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
    assert not accounts.change_session("session-id", "original", {"digest": "different"})
