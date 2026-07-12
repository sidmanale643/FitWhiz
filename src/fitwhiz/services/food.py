"""Deterministic food catalog and meal-history service."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.models.domain import FoodDraft, MealType, Nutrition
from tools.nutrition_store import MealItem, MealRequest, NutritionStore


class FoodService:
    def __init__(self, database: Database, nutrition_store: NutritionStore | None = None) -> None:
        self.database = database
        self.nutrition_store = nutrition_store

    def import_food(self, user_id: UUID, name: str, nutrition: Nutrition, *, aliases: list[str], portions: list[dict[str, object]], provenance: str) -> UUID:
        if not aliases or not portions or not provenance:
            raise ValueError("Food imports require aliases, portions, and provenance")
        food_id = uuid4()
        payload = nutrition.model_dump(mode="json") | {"aliases": aliases, "portions": portions, "provenance": provenance}
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id, created_at) VALUES (?, ?)", (str(user_id), datetime.now(UTC).isoformat()))
            conn.execute("INSERT INTO foods(id,user_id,name,nutrition_json,created_at) VALUES (?,?,?,?,?)", (str(food_id), str(user_id), name, json.dumps(payload), datetime.now(UTC).isoformat()))
        return food_id

    def search(self, user_id: UUID, query: str) -> list[dict[str, object]]:
        rows = []
        with self.database.transaction() as conn:
            for row in conn.execute("SELECT id,name,nutrition_json FROM foods WHERE user_id=? ORDER BY name", (str(user_id),)):
                data = json.loads(row["nutrition_json"])
                if query.lower() in row["name"].lower() or any(query.lower() in alias.lower() for alias in data.get("aliases", [])):
                    rows.append({"id": row["id"], "name": row["name"], "nutrition": data})
        return rows

    def log_meal(self, user_id: UUID, draft: FoodDraft, session_id: UUID | None = None) -> UUID:
        entry_id = uuid4()
        snapshot = draft.nutrition.model_dump(mode="json")
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id, created_at) VALUES (?, ?)", (str(user_id), datetime.now(UTC).isoformat()))
            conn.execute("INSERT INTO meal_entries(id,user_id,session_id,food_name,meal_type,quantity,unit,nutrition_snapshot_json,eaten_at,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)", (str(entry_id), str(user_id), str(session_id) if session_id else None, draft.name, draft.meal_type, draft.quantity, draft.unit, json.dumps(snapshot), (draft.eaten_at or datetime.now(UTC)).isoformat(), datetime.now(UTC).isoformat()))
        return entry_id

    def log_catalog_meal(
        self,
        user_id: UUID,
        *,
        food_id: str,
        quantity: float,
        unit: str,
        meal_type: MealType | None,
        eaten_at: datetime | None,
    ) -> UUID:
        if self.nutrition_store is None:
            raise RuntimeError("Nutrition store is unavailable")

        calculation = self.nutrition_store.calculate_meal(
            MealRequest(items=[MealItem(food_id=food_id, quantity=quantity, unit=unit)])
        )
        item = calculation["items"][0]
        values = item["nutrition"]
        required = ("energy_kcal", "protein_g", "carbohydrate_g", "total_fat_g")
        if any(values.get(key) is None for key in required):
            raise ValueError("The selected food does not have complete calorie and macro data.")

        draft = FoodDraft(
            name=str(item["name"]),
            quantity=quantity,
            unit=unit,
            meal_type=meal_type,
            eaten_at=eaten_at,
            nutrition=Nutrition(
                calories=float(values["energy_kcal"]),
                protein_g=float(values["protein_g"]),
                carbs_g=float(values["carbohydrate_g"]),
                fat_g=float(values["total_fat_g"]),
            ),
        )
        entry_id = uuid4()
        snapshot = draft.nutrition.model_dump(mode="json")
        with self.database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO users(id, created_at) VALUES (?, ?)", (str(user_id), datetime.now(UTC).isoformat()))
            conn.execute(
                "INSERT INTO meal_entries(id,user_id,session_id,catalog_food_id,food_name,meal_type,quantity,unit,nutrition_snapshot_json,eaten_at,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (str(entry_id), str(user_id), None, food_id, draft.name, draft.meal_type, draft.quantity, draft.unit, json.dumps(snapshot), (draft.eaten_at or datetime.now(UTC)).isoformat(), datetime.now(UTC).isoformat()),
            )
        return entry_id

    def totals(self, user_id: UUID, start: datetime, end: datetime) -> Nutrition:
        totals = {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}
        with self.database.transaction() as conn:
            for row in conn.execute("SELECT nutrition_snapshot_json FROM meal_entries WHERE user_id=? AND eaten_at>=? AND eaten_at<?", (str(user_id), start.isoformat(), end.isoformat())):
                item = json.loads(row["nutrition_snapshot_json"])
                for key in totals: totals[key] += item[key]
        return Nutrition(**totals)
