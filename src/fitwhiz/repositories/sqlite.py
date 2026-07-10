"""Repository operations that preserve user ownership and transaction boundaries."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database


def now() -> str:
    return datetime.now(UTC).isoformat()


class SqliteRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def ensure_user(self, user_id: UUID) -> None:
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id, created_at) VALUES (?, ?)", (str(user_id), now()))

    def create_session(self, user_id: UUID) -> UUID:
        self.ensure_user(user_id)
        session_id = uuid4()
        with self.database.transaction() as conn:
            conn.execute("INSERT INTO sessions(id, user_id, created_at) VALUES (?, ?, ?)", (str(session_id), str(user_id), now()))
        return session_id

    def create_pending_action(self, user_id: UUID, session_id: UUID, payload: dict[str, object]) -> UUID:
        self.ensure_user(user_id)
        action_id = uuid4()
        with self.database.transaction() as conn:
            conn.execute("INSERT INTO pending_actions(id, user_id, session_id, payload_json, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)", (str(action_id), str(user_id), str(session_id), json.dumps(payload), now()))
        return action_id

    def resolve_pending_action(self, user_id: UUID, session_id: UUID, action_id: UUID, confirmed: bool) -> dict[str, object]:
        """Atomically claim an active action so confirmation can only be applied once."""
        with self.database.transaction() as conn:
            row = conn.execute("SELECT payload_json FROM pending_actions WHERE id=? AND user_id=? AND session_id=? AND status='pending'", (str(action_id), str(user_id), str(session_id))).fetchone()
            if row is None:
                raise LookupError("No active pending action was found")
            status = "confirmed" if confirmed else "cancelled"
            conn.execute("UPDATE pending_actions SET status=?, resolved_at=? WHERE id=?", (status, now(), str(action_id)))
            return json.loads(row["payload_json"])
