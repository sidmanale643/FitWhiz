"""Deterministic exercise catalog, workout persistence, and volume summaries."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.models.domain import WorkoutDraft
from fitwhiz.services.exercise_catalog import ExerciseCatalogStore


class WorkoutService:
    def __init__(self, database: Database, exercise_catalog: ExerciseCatalogStore | None = None) -> None:
        self.database = database
        self.exercise_catalog = exercise_catalog

    def add_exercise(self, user_id: UUID, name: str, aliases: list[str] | None = None) -> UUID:
        exercise_id = uuid4()
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id, created_at) VALUES (?,?)", (str(user_id), datetime.now(UTC).isoformat()))
            conn.execute("INSERT INTO exercises(id,user_id,name,metadata_json,created_at) VALUES (?,?,?,?,?)", (str(exercise_id),str(user_id),name,json.dumps({"aliases": aliases or []}),datetime.now(UTC).isoformat()))
        return exercise_id

    def search(self, user_id: UUID, query: str) -> list[dict[str, str]]:
        with self.database.transaction() as conn:
            return [{"id": row["id"], "name": row["name"]} for row in conn.execute("SELECT id,name,metadata_json FROM exercises WHERE user_id=?",(str(user_id),)) if query.lower() in row["name"].lower() or any(query.lower() in x.lower() for x in json.loads(row["metadata_json"]).get("aliases", []))]

    def log(self, user_id: UUID, draft: WorkoutDraft, session_id: UUID | None = None) -> UUID:
        workout_id = uuid4()
        exercises = []
        for item in draft.exercises:
            exercise_name = item.exercise_name
            if item.catalog_exercise_id:
                if self.exercise_catalog is None:
                    raise ValueError("Exercise catalog is unavailable")
                exercise_name = str(self.exercise_catalog.get(item.catalog_exercise_id)["name"])
            exercises.append((item, exercise_name))
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id, created_at) VALUES (?,?)", (str(user_id), datetime.now(UTC).isoformat()))
            conn.execute("INSERT INTO workouts(id,user_id,session_id,name,started_at,completed_at,notes,created_at) VALUES (?,?,?,?,?,?,?,?)", (str(workout_id),str(user_id),str(session_id) if session_id else None,draft.name,(draft.started_at or datetime.now(UTC)).isoformat(),draft.completed_at.isoformat() if draft.completed_at else None,draft.notes,datetime.now(UTC).isoformat()))
            for item, exercise_name in exercises:
                conn.execute("INSERT INTO workout_exercises(id,user_id,workout_id,exercise_name,sets,reps,weight_kg,duration_seconds,catalog_exercise_id) VALUES (?,?,?,?,?,?,?,?,?)",(str(uuid4()),str(user_id),str(workout_id),exercise_name,item.sets,item.reps,item.weight_kg,item.duration_seconds,item.catalog_exercise_id))
        return workout_id

    def volume_by_exercise(self, user_id: UUID, name: str) -> float:
        with self.database.transaction() as conn:
            row=conn.execute("SELECT COALESCE(SUM(sets * COALESCE(reps,0) * COALESCE(weight_kg,0)),0) volume FROM workout_exercises WHERE user_id=? AND exercise_name=?",(str(user_id),name)).fetchone()
        return float(row["volume"])
