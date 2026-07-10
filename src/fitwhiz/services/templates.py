"""Persistence for reusable workout and meal-plan templates."""

import json
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.models.domain import MealPlanTemplateDraft, WorkoutTemplateDraft
from fitwhiz.services.exercise_catalog import ExerciseCatalogStore

TemplateKind = Literal["workout", "meal_plan"]
TemplateDraft = WorkoutTemplateDraft | MealPlanTemplateDraft


class TemplateService:
    def __init__(self, database: Database, exercise_catalog: ExerciseCatalogStore | None = None) -> None:
        self.database = database
        self.exercise_catalog = exercise_catalog

    def create(self, user_id: UUID, kind: TemplateKind, draft: TemplateDraft) -> dict[str, object]:
        template_id = uuid4()
        now = datetime.now(UTC).isoformat()
        content = draft.model_dump(mode="json", exclude={"name"})
        if kind == "workout":
            for exercise in content["exercises"]:
                catalog_id = exercise.get("catalog_exercise_id")
                if catalog_id:
                    if self.exercise_catalog is None:
                        raise ValueError("Exercise catalog is unavailable")
                    exercise["exercise_name"] = self.exercise_catalog.get(str(catalog_id))["name"]
        with self.database.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users(id, created_at) VALUES (?, ?)",
                (str(user_id), now),
            )
            conn.execute(
                "INSERT INTO templates(id,user_id,kind,name,content_json,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (str(template_id), str(user_id), kind, draft.name, json.dumps(content), now, now),
            )
        return {
            "id": template_id,
            "kind": kind,
            "name": draft.name,
            "content": content,
            "created_at": now,
            "updated_at": now,
        }

    def list(self, user_id: UUID) -> dict[str, list[dict[str, object]]]:
        result: dict[str, list[dict[str, object]]] = {"workouts": [], "meal_plans": []}
        with self.database.transaction() as conn:
            rows = conn.execute(
                "SELECT id,kind,name,content_json,created_at,updated_at FROM templates "
                "WHERE user_id=? ORDER BY updated_at DESC",
                (str(user_id),),
            ).fetchall()
        for row in rows:
            item = {
                "id": row["id"],
                "kind": row["kind"],
                "name": row["name"],
                "content": json.loads(row["content_json"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            result["workouts" if row["kind"] == "workout" else "meal_plans"].append(item)
        return result

    def delete(self, user_id: UUID, template_id: UUID) -> None:
        with self.database.transaction() as conn:
            deleted = conn.execute(
                "DELETE FROM templates WHERE id=? AND user_id=?",
                (str(template_id), str(user_id)),
            ).rowcount
        if not deleted:
            raise LookupError("Template not found")
