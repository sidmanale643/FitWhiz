"""Food suggestions from the nutrition dataset and the user's meal history."""

from __future__ import annotations

import json
import re
import unicodedata
from uuid import UUID

from fitwhiz.db.database import Database
from tools.nutrition_store import NutritionStore


def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return " ".join("".join(character if character.isalnum() else " " for character in folded.lower()).split())


def serving_parts(description: str) -> tuple[float, str]:
    """Turn a display serving such as '3 medium idlis' into editable amount and unit fields."""
    match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(.*\S)\s*$", description)
    if match is None:
        return 1, "serving"
    quantity = float(match.group(1))
    remainder = match.group(2).strip()
    first_word = remainder.split(maxsplit=1)[0].lower()
    simple_units = {
        "g", "gram", "grams", "kg", "ml", "cup", "cups", "glass", "glasses", "bowl", "bowls",
        "plate", "plates", "piece", "pieces", "medium", "small", "large", "tablespoon", "tablespoons",
        "teaspoon", "teaspoons", "serving", "servings",
    }
    unit = first_word if first_word in simple_units else remainder
    return quantity, unit[:30]


class FoodCatalogStore:
    def __init__(self, nutrition_store: NutritionStore) -> None:
        self.nutrition_store = nutrition_store

    @staticmethod
    def _history(database: Database, user_id: UUID, clean_query: str) -> list[dict[str, object]]:
        with database.transaction() as connection:
            rows = connection.execute(
                """
                SELECT catalog_food_id,food_name,quantity,unit,nutrition_snapshot_json,eaten_at
                FROM meal_entries
                WHERE user_id=? AND food_name IS NOT NULL
                ORDER BY eaten_at DESC,id DESC
                """,
                (str(user_id),),
            ).fetchall()

        by_name: dict[str, dict[str, object]] = {}
        for row in rows:
            if row["catalog_food_id"] is None:
                continue
            normalized_name = normalize(row["food_name"])
            if clean_query not in normalized_name:
                continue
            if normalized_name not in by_name:
                nutrition = json.loads(row["nutrition_snapshot_json"])
                by_name[normalized_name] = {
                    "id": row["catalog_food_id"],
                    "name": row["food_name"],
                    "category": None,
                    "serving_description": f'{row["quantity"]:g} {row["unit"]}',
                    "serving_weight_g": None,
                    "nutrition": {
                        "calories": nutrition.get("calories", 0),
                        "protein_g": nutrition.get("protein_g", 0),
                        "carbs_g": nutrition.get("carbs_g", 0),
                        "fat_g": nutrition.get("fat_g", 0),
                    },
                    "quantity": row["quantity"],
                    "unit": row["unit"],
                    "usage_count": 0,
                    "last_used_at": row["eaten_at"],
                    "source": "history",
                }
            by_name[normalized_name]["usage_count"] = int(by_name[normalized_name]["usage_count"]) + 1
        return list(by_name.values())

    def search(self, query: str, limit: int, database: Database, user_id: UUID) -> list[dict[str, object]]:
        clean_query = normalize(query)
        if len(clean_query) < 2:
            return []

        history = self._history(database, user_id, clean_query)
        dataset = self.nutrition_store.search(query, limit=limit)["foods"]
        history_names = {normalize(str(item["name"])) for item in history}
        catalog = []
        for item in dataset:
            if normalize(str(item["name"])) in history_names:
                continue
            nutrition = item["nutrition_per_serving"]
            quantity, unit = serving_parts(item["standard_serving_description"])
            catalog.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "category": item["category"],
                    "serving_description": item["standard_serving_description"],
                    "serving_weight_g": item["standard_serving_weight_g"],
                    "nutrition": {
                        "calories": nutrition["energy_kcal"],
                        "protein_g": nutrition["protein_g"],
                        "carbs_g": nutrition["carbohydrate_g"],
                        "fat_g": nutrition["total_fat_g"],
                    },
                    "quantity": quantity,
                    "unit": unit,
                    "usage_count": 0,
                    "last_used_at": None,
                    "source": "catalog",
                }
            )

        history.sort(key=lambda item: (-int(item["usage_count"]), str(item["name"])))
        return (history + catalog)[:limit]
