"""The sole shared path for turning a write draft into persisted domain data."""

import json
import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.models.domain import (
    FoodDraft,
    MeasurementDraft,
    PendingAction,
    ProfileDraft,
    ProfileSetupPendingAction,
    TargetDraft,
    WorkoutDraft,
    PlanDraft,
)
from fitwhiz.services.safety import SafetyPolicy
from fitwhiz.services.exercise_catalog import ExerciseCatalogStore

logger = logging.getLogger(__name__)


class ConfirmationEngine:
    def __init__(self, database: Database, safety_policy: SafetyPolicy | None = None, exercise_catalog: ExerciseCatalogStore | None = None) -> None:
        self.database = database
        self.safety_policy = safety_policy or SafetyPolicy()
        self.exercise_catalog = exercise_catalog

    def draft(self, user_id: UUID, session_id: UUID, action: PendingAction, client_message_id: str) -> tuple[UUID, PendingAction]:
        """Create a draft, or return the prior result for a retried client message."""
        self.safety_policy.validate_action(action)
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id,created_at) VALUES (?,?)", (str(user_id), self._now()))
            conn.execute("INSERT OR IGNORE INTO sessions(id,user_id,created_at) VALUES (?,?,?)", (str(session_id), str(user_id), self._now()))
            row = conn.execute("SELECT id,payload_json FROM pending_actions WHERE session_id=? AND client_message_id=?", (str(session_id), client_message_id)).fetchone()
            if row:
                logger.info("pending_action_reused session_id=%s action_id=%s", session_id, row["id"])
                return UUID(row["id"]), self._action(row["payload_json"])
            action_id = uuid4()
            try:
                conn.execute("INSERT INTO pending_actions(id,user_id,session_id,payload_json,status,created_at,client_message_id) VALUES (?,?,?,?, 'pending', ?,?)", (str(action_id),str(user_id),str(session_id),action.model_dump_json(),self._now(),client_message_id))
            except Exception as exc:
                if "one_pending_action_per_session" in str(exc) or "pending_actions.session_id" in str(exc):
                    raise ValueError("Confirm, correct, or cancel the existing pending action first.") from exc
                raise
            logger.info("pending_action_created session_id=%s action_id=%s kind=%s", session_id, action_id, action.kind)
            return action_id, action

    def correct(self, user_id: UUID, session_id: UUID, action_id: UUID, replacement: PendingAction) -> PendingAction:
        with self.database.transaction() as conn:
            changed = conn.execute("UPDATE pending_actions SET payload_json=? WHERE id=? AND user_id=? AND session_id=? AND status='pending'", (replacement.model_dump_json(),str(action_id),str(user_id),str(session_id))).rowcount
            if not changed: raise LookupError("No active pending action was found")
        return replacement

    def cancel(self, user_id: UUID, session_id: UUID, action_id: UUID) -> None:
        with self.database.transaction() as conn:
            changed=conn.execute("UPDATE pending_actions SET status='cancelled',resolved_at=? WHERE id=? AND user_id=? AND session_id=? AND status='pending'",(self._now(),str(action_id),str(user_id),str(session_id))).rowcount
            if not changed: raise LookupError("No active pending action was found")
        logger.info("pending_action_cancelled session_id=%s action_id=%s", session_id, action_id)

    def confirm(self, user_id: UUID, session_id: UUID, action_id: UUID) -> dict[str, str]:
        """Apply a draft and mark it resolved in one SQLite transaction."""
        with self.database.transaction() as conn:
            row=conn.execute("SELECT payload_json,result_json,status FROM pending_actions WHERE id=? AND user_id=? AND session_id=?",(str(action_id),str(user_id),str(session_id))).fetchone()
            if row is None: raise LookupError("Pending action not found")
            if row["status"] == "confirmed":
                logger.info("pending_action_confirmation_reused session_id=%s action_id=%s", session_id, action_id)
                return json.loads(row["result_json"])
            if row["status"] != "pending": raise ValueError("This pending action was cancelled")
            action=self._action(row["payload_json"])
            result=self._commit(conn,user_id,session_id,action)
            conn.execute("UPDATE pending_actions SET status='confirmed',resolved_at=?,result_json=? WHERE id=?",(self._now(),json.dumps(result),str(action_id)))
            logger.info("pending_action_confirmed session_id=%s action_id=%s kind=%s", session_id, action_id, result["kind"])
            return result

    def _commit(self, conn: object, user_id: UUID, session_id: UUID, action: object) -> dict[str, str]:
        kind=action.kind
        if kind == "food":
            draft: FoodDraft=action.draft; item_id=uuid4()
            conn.execute("INSERT INTO meal_entries(id,user_id,session_id,food_name,meal_type,quantity,unit,nutrition_snapshot_json,eaten_at,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",(str(item_id),str(user_id),str(session_id),draft.name,draft.meal_type,draft.quantity,draft.unit,draft.nutrition.model_dump_json(),(draft.eaten_at or datetime.now(UTC)).isoformat(),self._now()))
        elif kind == "workout":
            draft: WorkoutDraft=action.draft; item_id=uuid4()
            conn.execute("INSERT INTO workouts(id,user_id,session_id,name,started_at,completed_at,notes,created_at) VALUES (?,?,?,?,?,?,?,?)",(str(item_id),str(user_id),str(session_id),draft.name,(draft.started_at or datetime.now(UTC)).isoformat(),draft.completed_at.isoformat() if draft.completed_at else None,draft.notes,self._now()))
            for exercise in draft.exercises:
                exercise_name = exercise.exercise_name
                if exercise.catalog_exercise_id:
                    if self.exercise_catalog is None:
                        raise ValueError("Exercise catalog is unavailable")
                    exercise_name = str(self.exercise_catalog.get(exercise.catalog_exercise_id)["name"])
                conn.execute("INSERT INTO workout_exercises(id,user_id,workout_id,exercise_name,sets,reps,weight_kg,duration_seconds,catalog_exercise_id) VALUES (?,?,?,?,?,?,?,?,?)",(str(uuid4()),str(user_id),str(item_id),exercise_name,exercise.sets,exercise.reps,exercise.weight_kg,exercise.duration_seconds,exercise.catalog_exercise_id))
        elif kind == "measurement":
            draft: MeasurementDraft=action.draft; item_id=uuid4(); conn.execute("INSERT INTO measurements(id,user_id,measured_on,values_json,created_at) VALUES (?,?,?,?,?)",(str(item_id),str(user_id),draft.measured_on.isoformat(),draft.model_dump_json(),self._now()))
        elif kind == "target":
            draft: TargetDraft=action.draft; item_id=uuid4(); conn.execute("UPDATE targets SET active=0 WHERE user_id=?",(str(user_id),)); conn.execute("INSERT INTO targets(id,user_id,values_json,active,created_at) VALUES (?,?,?,?,?)",(str(item_id),str(user_id),draft.model_dump_json(),1,self._now()))
        elif kind == "profile":
            draft: ProfileDraft=action.draft; item_id=user_id; conn.execute("UPDATE users SET profile_json=?,display_name=? WHERE id=?",(draft.model_dump_json(),draft.display_name,str(user_id)))
        elif kind == "profile_setup":
            action: ProfileSetupPendingAction
            item_id = user_id
            conn.execute("UPDATE users SET profile_json=?,display_name=? WHERE id=?", (action.profile.model_dump_json(), action.profile.display_name, str(user_id)))
            conn.execute("UPDATE targets SET active=0 WHERE user_id=?", (str(user_id),))
            target_id = uuid4()
            conn.execute("INSERT INTO targets(id,user_id,values_json,active,created_at) VALUES (?,?,?,?,?)", (str(target_id), str(user_id), action.target.model_dump_json(), 1, self._now()))
            measurement_id = uuid4()
            conn.execute("INSERT INTO measurements(id,user_id,measured_on,values_json,created_at) VALUES (?,?,?,?,?)", (str(measurement_id), str(user_id), action.measured_on.isoformat(), json.dumps({"measured_on": action.measured_on.isoformat(), "weight_kg": action.profile.current_weight_kg}), self._now()))
        elif kind == "plan":
            draft: PlanDraft=action.draft; item_id=uuid4(); conn.execute("INSERT INTO plans(id,user_id,kind,title,content_json,created_at) VALUES (?,?,?,?,?,?)",(str(item_id),str(user_id),draft.kind,draft.title,json.dumps(draft.content),self._now()))
        else: raise ValueError(f"Unsupported pending action: {kind}")
        return {"kind": kind, "id": str(item_id)}

    @staticmethod
    def _action(payload: str) -> PendingAction: return __import__("pydantic").TypeAdapter(PendingAction).validate_json(payload)
    @staticmethod
    def _now() -> str: return datetime.now(UTC).isoformat()
