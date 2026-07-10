"""Confirmed profile, target, and measurement persistence with trend-only progress."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.models.domain import MeasurementDraft, ProfileDraft, TargetDraft


class InsufficientProgressData(LookupError):
    pass


class ProgressService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def apply_profile(self, user_id: UUID, draft: ProfileDraft) -> None:
        """Called only by the confirmation workflow after user acceptance."""
        with self.database.transaction() as conn:
            conn.execute("INSERT INTO users(id, profile_json, display_name, created_at) VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET profile_json=excluded.profile_json, display_name=excluded.display_name", (str(user_id), draft.model_dump_json(), draft.display_name, datetime.now(UTC).isoformat()))

    def apply_measurement(self, user_id: UUID, draft: MeasurementDraft) -> UUID:
        measurement_id = uuid4()
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id,created_at) VALUES (?,?)", (str(user_id), datetime.now(UTC).isoformat()))
            conn.execute("INSERT INTO measurements(id,user_id,measured_on,values_json,created_at) VALUES (?,?,?,?,?)", (str(measurement_id), str(user_id), draft.measured_on.isoformat(), draft.model_dump_json(), datetime.now(UTC).isoformat()))
        return measurement_id

    def apply_target(self, user_id: UUID, draft: TargetDraft) -> UUID:
        target_id = uuid4()
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id,created_at) VALUES (?,?)", (str(user_id), datetime.now(UTC).isoformat()))
            conn.execute("UPDATE targets SET active=0 WHERE user_id=? AND active=1", (str(user_id),))
            conn.execute("INSERT INTO targets(id,user_id,values_json,active,created_at) VALUES (?,?,?,?,?)", (str(target_id), str(user_id), draft.model_dump_json(), 1, datetime.now(UTC).isoformat()))
        return target_id

    def target_proposal(self, draft: TargetDraft, assumptions: Sequence[str]) -> dict[str, object]:
        return {"draft": draft.model_dump(mode="json"), "assumptions": list(assumptions)}

    def weight_trend(self, user_id: UUID) -> dict[str, float]:
        with self.database.transaction() as conn:
            values = [json.loads(row["values_json"]).get("weight_kg") for row in conn.execute("SELECT values_json FROM measurements WHERE user_id=? ORDER BY measured_on", (str(user_id),))]
        weights = [value for value in values if value is not None]
        if len(weights) < 2:
            raise InsufficientProgressData("At least two weight measurements are needed to report a trend.")
        return {"first_weight_kg": weights[0], "latest_weight_kg": weights[-1], "change_kg": weights[-1] - weights[0]}
