"""Record storage for SQLite and DynamoDB.

Business rules live in the repository. These stores only read and write JSON
payloads so both backends keep the same entity layout.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Protocol

from .errors import Conflict


class RecordStore(Protocol):
    def transaction(self) -> Iterator[None]: ...

    def put(
        self,
        kind: str,
        farm_id: str,
        entity_id: str,
        payload: str,
        position: int,
        *,
        overwrite: bool,
    ) -> None: ...

    def compare_and_swap(self, kind: str, farm_id: str, entity_id: str, expected: str, replacement: str) -> bool: ...

    def get(self, kind: str, farm_id: str, entity_id: str) -> str | None: ...

    def list(self, kind: str, farm_id: str) -> list[tuple[int, str, str]]: ...

    def delete(self, kind: str, farm_id: str, entity_id: str) -> bool: ...

    def delete_farm(self, farm_id: str) -> None: ...

    def find(self, kind: str, entity_id: str) -> tuple[str, str] | None: ...


class SqliteStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._depth = 0
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS records (
                kind TEXT NOT NULL,
                farm_id TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                payload TEXT NOT NULL,
                PRIMARY KEY (kind, farm_id, entity_id)
            )
            """
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS records_entity ON records(kind, entity_id)"
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            self._depth += 1
            begin = self._depth == 1
            try:
                if begin:
                    self._conn.execute("BEGIN IMMEDIATE")
                yield
                if begin:
                    self._conn.commit()
            except Exception:
                if begin:
                    self._conn.rollback()
                raise
            finally:
                self._depth -= 1

    def put(
        self,
        kind: str,
        farm_id: str,
        entity_id: str,
        payload: str,
        position: int,
        *,
        overwrite: bool,
    ) -> None:
        with self._lock:
            values = (kind, farm_id, entity_id, position, payload)
            try:
                if overwrite:
                    self._conn.execute(
                        """
                        INSERT INTO records (kind, farm_id, entity_id, position, payload)
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(kind, farm_id, entity_id) DO UPDATE SET
                            position=excluded.position,
                            payload=excluded.payload
                        """,
                        values,
                    )
                else:
                    self._conn.execute(
                        """
                        INSERT INTO records (kind, farm_id, entity_id, position, payload)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        values,
                    )
            except sqlite3.IntegrityError as exc:
                raise Conflict(f"{kind} {entity_id} already exists") from exc

    def compare_and_swap(self, kind: str, farm_id: str, entity_id: str, expected: str, replacement: str) -> bool:
        with self._lock:
            result = self._conn.execute(
                "UPDATE records SET payload=? WHERE kind=? AND farm_id=? AND entity_id=? AND payload=?",
                (replacement, kind, farm_id, entity_id, expected),
            )
            return result.rowcount == 1

    def get(self, kind: str, farm_id: str, entity_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT payload FROM records
                WHERE kind=? AND farm_id=? AND entity_id=?
                """,
                (kind, farm_id, entity_id),
            ).fetchone()
            return None if row is None else str(row["payload"])

    def list(self, kind: str, farm_id: str) -> list[tuple[int, str, str]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT position, entity_id, payload FROM records
                WHERE kind=? AND farm_id=?
                ORDER BY position, entity_id
                """,
                (kind, farm_id),
            ).fetchall()
            return [(int(row["position"]), str(row["entity_id"]), str(row["payload"])) for row in rows]

    def delete(self, kind: str, farm_id: str, entity_id: str) -> bool:
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM records WHERE kind=? AND farm_id=? AND entity_id=?",
                (kind, farm_id, entity_id),
            )
            return cursor.rowcount > 0

    def delete_farm(self, farm_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM records WHERE farm_id=?", (farm_id,))

    def find(self, kind: str, entity_id: str) -> tuple[str, str] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT farm_id, payload FROM records WHERE kind=? AND entity_id=?",
                (kind, entity_id),
            ).fetchone()
            if row is None:
                return None
            return str(row["farm_id"]), str(row["payload"])


class KeyValue(Protocol):
    def put(self, item: dict, overwrite: bool) -> None: ...

    def compare_and_swap(self, pk: str, sk: str, expected: str, replacement: str) -> bool: ...

    def get(self, pk: str, sk: str) -> dict | None: ...

    def delete(self, pk: str, sk: str) -> None: ...

    def query_pk(self, pk: str) -> list[dict]: ...

    def scan_farm(self, farm_id: str) -> list[dict]: ...


def _conditional(exc: Exception) -> bool:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    return response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


class BotoKeyValue:
    """Adapter over a boto3 DynamoDB Table resource. Credentials come from the environment."""

    def __init__(self, table):
        self.table = table

    def put(self, item: dict, overwrite: bool) -> None:
        kwargs = {"Item": item}
        if not overwrite:
            kwargs["ConditionExpression"] = "attribute_not_exists(pk) AND attribute_not_exists(sk)"
        try:
            self.table.put_item(**kwargs)
        except Exception as exc:
            if _conditional(exc):
                raise Conflict(f"{item['kind']} {item['entity_id']} already exists") from exc
            raise

    def compare_and_swap(self, pk: str, sk: str, expected: str, replacement: str) -> bool:
        try:
            self.table.update_item(
                Key={"pk": pk, "sk": sk},
                ConditionExpression="#payload = :expected",
                UpdateExpression="SET #payload = :replacement",
                ExpressionAttributeNames={"#payload": "payload"},
                ExpressionAttributeValues={":expected": expected, ":replacement": replacement},
            )
        except Exception as exc:
            if _conditional(exc):
                return False
            raise
        return True

    def get(self, pk: str, sk: str) -> dict | None:
        found = self.table.get_item(Key={"pk": pk, "sk": sk}, ConsistentRead=True).get("Item")
        return dict(found) if found else None

    def delete(self, pk: str, sk: str) -> None:
        self.table.delete_item(Key={"pk": pk, "sk": sk})

    def query_pk(self, pk: str) -> list[dict]:
        from boto3.dynamodb.conditions import Key

        items: list[dict] = []
        token = None
        while True:
            kwargs = {"KeyConditionExpression": Key("pk").eq(pk), "ConsistentRead": True}
            if token:
                kwargs["ExclusiveStartKey"] = token
            response = self.table.query(**kwargs)
            items.extend(response.get("Items", []))
            token = response.get("LastEvaluatedKey")
            if not token:
                return [dict(item) for item in items]

    def scan_farm(self, farm_id: str) -> list[dict]:
        from boto3.dynamodb.conditions import Attr

        items: list[dict] = []
        token = None
        while True:
            kwargs = {"FilterExpression": Attr("farm_id").eq(farm_id)}
            if token:
                kwargs["ExclusiveStartKey"] = token
            response = self.table.scan(**kwargs)
            items.extend(response.get("Items", []))
            token = response.get("LastEvaluatedKey")
            if not token:
                return [dict(item) for item in items]


class DynamoStore:
    """Farm-partitioned items: profile, crops, resources, markets, plans and simulations."""

    def __init__(self, table: KeyValue):
        self.table = table

    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield

    def _key(self, kind: str, farm_id: str, entity_id: str) -> tuple[str, str]:
        if kind in {"user", "session"}:
            return "AUTH#" + kind + "#" + entity_id, kind.upper()
        if kind == "owned_farm":
            return f"OWNER#{farm_id}", f"FARM#{entity_id}"
        if kind == "waste":
            return f"FARM#{farm_id}", f"WASTE#{entity_id}"
        if kind == "plan":
            return f"PLAN#{entity_id}", "PLAN"
        if kind == "plan_meta":
            return f"FARM#{farm_id}", f"PLAN_META#{entity_id}"
        if kind == "simulation":
            return f"SIM#{entity_id}", "SIM"
        sk = {
            "farm": "FARM",
            "resource": "RESOURCE",
            "markets_meta": "MARKETS",
        }.get(kind)
        if kind == "crop":
            sk = f"CROP#{entity_id}"
        elif kind == "market":
            sk = f"MARKET#{entity_id}"
        elif kind == "irrigation_plot":
            sk = f"IRR_PLOT#{entity_id}"
        elif kind == "irrigation_log":
            sk = f"IRR_LOG#{entity_id}"
        elif kind == "waste":
            sk = f"WASTE#{entity_id}"
        if sk is None:
            raise ValueError(f"Unknown record kind {kind}")
        return f"FARM#{farm_id}", sk

    def put(
        self,
        kind: str,
        farm_id: str,
        entity_id: str,
        payload: str,
        position: int,
        *,
        overwrite: bool,
    ) -> None:
        pk, sk = self._key(kind, farm_id, entity_id)
        self.table.put(
            {
                "pk": pk,
                "sk": sk,
                "kind": kind,
                "farm_id": farm_id,
                "entity_id": entity_id,
                "position": position,
                "payload": payload,
            },
            overwrite,
        )

    def compare_and_swap(self, kind: str, farm_id: str, entity_id: str, expected: str, replacement: str) -> bool:
        pk, sk = self._key(kind, farm_id, entity_id)
        return self.table.compare_and_swap(pk, sk, expected, replacement)

    def get(self, kind: str, farm_id: str, entity_id: str) -> str | None:
        pk, sk = self._key(kind, farm_id, entity_id)
        item = self.table.get(pk, sk)
        return None if item is None else str(item["payload"])

    def list(self, kind: str, farm_id: str) -> list[tuple[int, str, str]]:
        partition = "OWNER" if kind == "owned_farm" else "FARM"
        items = [item for item in self.table.query_pk(f"{partition}#{farm_id}") if item.get("kind") == kind]
        items.sort(key=lambda item: (int(item["position"]), str(item["entity_id"])))
        return [(int(item["position"]), str(item["entity_id"]), str(item["payload"])) for item in items]

    def delete(self, kind: str, farm_id: str, entity_id: str) -> bool:
        pk, sk = self._key(kind, farm_id, entity_id)
        if self.table.get(pk, sk) is None:
            return False
        self.table.delete(pk, sk)
        return True

    def delete_farm(self, farm_id: str) -> None:
        for item in self.table.scan_farm(farm_id):
            self.table.delete(str(item["pk"]), str(item["sk"]))

    def find(self, kind: str, entity_id: str) -> tuple[str, str] | None:
        pk, sk = self._key(kind, "", entity_id)
        item = self.table.get(pk, sk)
        if item is None:
            return None
        return str(item["farm_id"]), str(item["payload"])
