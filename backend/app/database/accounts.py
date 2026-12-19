"""Account and refresh-session records in the shared record store."""
import json
from dataclasses import dataclass

from .store import RecordStore


@dataclass
class Accounts:
    store: RecordStore

    def user(self, email: str) -> dict | None:
        raw = self.store.get("user", "", email)
        return json.loads(raw) if raw else None

    def create_user(self, email: str, user_id: str, password_hash: str) -> None:
        self.store.put("user", "", email, json.dumps({"id": user_id, "password_hash": password_hash}),
                       0, overwrite=False)

    def session(self, session_id: str) -> str | None:
        return self.store.get("session", "", session_id)

    def create_session(self, session_id: str, session: dict) -> None:
        self.store.put("session", "", session_id, json.dumps(session), 0, overwrite=False)

    def change_session(self, session_id: str, previous: str, updated: dict) -> bool:
        return self.store.compare_and_swap("session", "", session_id, previous, json.dumps(updated))
