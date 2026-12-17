"""Choose SQLite or DynamoDB from the environment. No credentials are stored here."""
from __future__ import annotations

import os
from pathlib import Path

from ..observability import log_event
from .repository import FarmRepository
from .seed import seed_demo
from .store import BotoKeyValue, DynamoStore, SqliteStore

_repository: FarmRepository | None = None


def sqlite_path() -> Path:
    return Path(os.getenv("HARVESTCLOCK_SQLITE_PATH", "data/harvestclock.sqlite"))


def build_repository() -> FarmRepository:
    kind = os.getenv("HARVESTCLOCK_REPOSITORY", "sqlite").strip().lower()
    if kind in {"", "sqlite"}:
        store = SqliteStore(sqlite_path())
        log_event("repository.selected", backend="sqlite", path=str(sqlite_path()))
        return FarmRepository(store)
    if kind == "dynamodb":
        import boto3

        kwargs: dict[str, str] = {}
        region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
        if region:
            kwargs["region_name"] = region
        endpoint = os.getenv("DYNAMODB_ENDPOINT_URL")
        if endpoint:
            kwargs["endpoint_url"] = endpoint
        table_name = os.getenv("HARVESTCLOCK_TABLE", "harvestclock")
        table = boto3.resource("dynamodb", **kwargs).Table(table_name)
        log_event("repository.selected", backend="dynamodb", table=table_name, region=region or "")
        return FarmRepository(DynamoStore(BotoKeyValue(table)))
    raise RuntimeError("HARVESTCLOCK_REPOSITORY must be sqlite or dynamodb")


def get_repository() -> FarmRepository:
    global _repository
    if _repository is None:
        _repository = build_repository()
        seed_demo(_repository)
    return _repository


def reset_repository() -> None:
    """Drop the cached repository so tests can point at a new database."""
    global _repository
    store = getattr(_repository, "store", None)
    close = getattr(store, "close", None)
    if callable(close):
        close()
    _repository = None
