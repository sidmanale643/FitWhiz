"""Read-only queries and calculations over the Indian food dataset."""

from __future__ import annotations

import ast
import json
import sqlite3
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "dataset/data/nutrition/indian_food_nutrition.sqlite3"
NUTRIENT_FIELDS = (
    "energy_kcal",
    "protein_g",
    "carbohydrate_g",
    "total_fat_g",
    "saturated_fat_g",
    "monounsaturated_fat_g",
    "polyunsaturated_fat_g",
    "trans_fat_g",
    "fiber_g",
    "total_sugars_g",
    "added_sugars_g",
    "sodium_mg",
    "cholesterol_mg",
    "calcium_mg",
    "iron_mg",
    "magnesium_mg",
    "phosphorus_mg",
    "potassium_mg",
    "zinc_mg",
    "vitamin_a_mcg",
    "vitamin_c_mg",
    "vitamin_b12_mcg",
    "folate_mcg",
)


class MealItem(BaseModel):
    """A dataset food and the amount eaten."""

    food_id: str = Field(min_length=1, description="Stable food ID returned by search_indian_foods.")
    quantity: float = Field(gt=0, le=100_000)
    unit: Literal["g", "serving"] = "serving"


class MealRequest(BaseModel):
    """A bounded list of foods to total."""

    items: list[MealItem] = Field(min_length=1, max_length=50)


class FoodComparisonRequest(BaseModel):
    """Foods and basis used for a side-by-side comparison."""

    food_ids: list[str] = Field(min_length=2, max_length=10)
    basis: Literal["per_100g", "per_serving"] = "per_100g"

    @model_validator(mode="after")
    def food_ids_must_be_unique(self) -> "FoodComparisonRequest":
        if len(set(self.food_ids)) != len(self.food_ids):
            raise ValueError("food_ids must be unique")
        return self


def _decode(value: Any) -> Any:
    if value is None or not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        try:
            return ast.literal_eval(value)
        except (SyntaxError, ValueError):
            return value


def _rounded(values: dict[str, float]) -> dict[str, float]:
    return {key: round(value, 2) for key, value in values.items()}


class NutritionStore:
    """Small read-only data access layer that opens one SQLite connection per call."""

    def __init__(self, database_path: str | Path = DEFAULT_DATABASE_PATH) -> None:
        candidate = Path(database_path)
        self.database_path = (candidate if candidate.is_absolute() else PROJECT_ROOT / candidate).resolve()

    def _connect(self) -> sqlite3.Connection:
        if not self.database_path.is_file():
            raise FileNotFoundError(f"Nutrition database not found: {self.database_path}")
        connection = sqlite3.connect(f"file:{self.database_path}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        return connection

    def search(self, query: str, category: str | None = None, limit: int = 10) -> dict[str, Any]:
        clean_query = query.strip()
        if not clean_query:
            raise ValueError("query must not be blank")
        if not 1 <= limit <= 25:
            raise ValueError("limit must be between 1 and 25")
        pattern = f"%{clean_query.lower()}%"
        prefix = f"{clean_query.lower()}%"
        sql = """
            SELECT f.id, f.name, f.alternate_names, f.category, f.subcategory,
                   f.standard_serving_description, f.standard_serving_weight_g,
                   n.energy_kcal, n.protein_g, n.carbohydrate_g, n.total_fat_g,
                   q.confidence, q.is_estimated
            FROM foods AS f
            JOIN nutrition_per_serving AS n ON n.food_id = f.id
            JOIN data_quality AS q ON q.food_id = f.id
            WHERE (lower(f.id) LIKE ? OR lower(f.name) LIKE ? OR lower(COALESCE(f.alternate_names, '')) LIKE ?)
        """
        parameters: list[Any] = [pattern, pattern, pattern]
        if category:
            sql += " AND lower(f.category) = lower(?)"
            parameters.append(category.strip())
        sql += """
            ORDER BY
                CASE
                    WHEN lower(f.id) = lower(?) OR lower(f.name) = lower(?) THEN 0
                    WHEN lower(f.id) LIKE ? OR lower(f.name) LIKE ? THEN 1
                    ELSE 2
                END,
                f.name
            LIMIT ?
        """
        parameters.extend([clean_query, clean_query, prefix, prefix, limit])
        with self._connect() as connection:
            rows = connection.execute(sql, parameters).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["alternate_names"] = _decode(item["alternate_names"]) or []
            item["is_estimated"] = bool(item["is_estimated"])
            item["nutrition_per_serving"] = {
                key: item.pop(key) for key in ("energy_kcal", "protein_g", "carbohydrate_g", "total_fat_g")
            }
            results.append(item)
        return {"query": clean_query, "category": category, "count": len(results), "foods": results}

    def get_food(self, food_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT f.*, q.confidence, q.method, q.is_estimated, q.manually_reviewed,
                       q.last_researched_at, q.last_verified_at, q.limitations
                FROM foods AS f
                JOIN data_quality AS q ON q.food_id = f.id
                WHERE f.id = ?
                """,
                (food_id,),
            ).fetchone()
            if row is None:
                raise LookupError(f"Unknown food_id: {food_id}")
            per_100g = connection.execute(
                "SELECT * FROM nutrition_per_100g WHERE food_id = ?", (food_id,)
            ).fetchone()
            per_serving = connection.execute(
                "SELECT * FROM nutrition_per_serving WHERE food_id = ?", (food_id,)
            ).fetchone()
            sources = connection.execute(
                """
                SELECT s.id, s.organization, s.title, s.url, s.accessed_on, s.source_type, s.country
                FROM sources AS s
                JOIN food_sources AS fs ON fs.source_id = s.id
                WHERE fs.food_id = ? ORDER BY s.id
                """,
                (food_id,),
            ).fetchall()
            ingredients = connection.execute(
                "SELECT name, weight_g, source_id FROM recipe_ingredients WHERE food_id = ? ORDER BY id",
                (food_id,),
            ).fetchall()

        food = dict(row)
        for field in ("alternate_names", "local_names", "regions", "dietary_tags", "allergens", "standard_serving_size_details", "limitations"):
            food[field] = _decode(food.get(field))
        quality = {
            key: food.pop(key)
            for key in ("confidence", "method", "is_estimated", "manually_reviewed", "last_researched_at", "last_verified_at", "limitations")
        }
        quality["is_estimated"] = bool(quality["is_estimated"])
        quality["manually_reviewed"] = bool(quality["manually_reviewed"])
        food["recipe_is_recipe_based"] = bool(food["recipe_is_recipe_based"])
        return {
            "food": food,
            "nutrition_per_100g": self._nutrition_row(per_100g),
            "nutrition_per_serving": self._nutrition_row(per_serving),
            "recipe_ingredients": [dict(item) for item in ingredients],
            "data_quality": quality,
            "sources": [dict(source) for source in sources],
        }

    def categories(self) -> dict[str, Any]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT category, COUNT(*) AS food_count FROM foods GROUP BY category ORDER BY category"
            ).fetchall()
        return {"categories": [dict(row) for row in rows], "total_foods": sum(row["food_count"] for row in rows)}

    def status(self) -> dict[str, Any]:
        with self._connect() as connection:
            version = connection.execute(
                "SELECT * FROM dataset_versions ORDER BY id DESC LIMIT 1"
            ).fetchone()
            confidence = connection.execute(
                "SELECT confidence, COUNT(*) AS food_count FROM data_quality GROUP BY confidence ORDER BY confidence"
            ).fetchall()
        return {
            "database_path": str(self.database_path),
            "version": dict(version) if version else None,
            "confidence_counts": [dict(row) for row in confidence],
        }

    def calculate_meal(self, request: MealRequest) -> dict[str, Any]:
        entries: list[dict[str, Any]] = []
        totals = {field: 0.0 for field in NUTRIENT_FIELDS}
        known_counts = {field: 0 for field in NUTRIENT_FIELDS}

        for item in request.items:
            record = self.get_food(item.food_id)
            food = record["food"]
            if item.unit == "g":
                factor = item.quantity / 100
                basis = record["nutrition_per_100g"]
                consumed_weight_g = item.quantity
            else:
                factor = item.quantity
                basis = record["nutrition_per_serving"]
                consumed_weight_g = item.quantity * food["standard_serving_weight_g"]
            nutrients: dict[str, float | None] = {}
            for field in NUTRIENT_FIELDS:
                value = basis.get(field)
                nutrients[field] = round(value * factor, 2) if value is not None else None
                if value is not None:
                    totals[field] += value * factor
                    known_counts[field] += 1
            entries.append(
                {
                    "food_id": item.food_id,
                    "name": food["name"],
                    "quantity": item.quantity,
                    "unit": item.unit,
                    "consumed_weight_g": round(consumed_weight_g, 2),
                    "nutrition": nutrients,
                    "confidence": record["data_quality"]["confidence"],
                    "is_estimated": record["data_quality"]["is_estimated"],
                }
            )

        incomplete = [field for field, count in known_counts.items() if count != len(entries)]
        return {
            "items": entries,
            "totals": _rounded(totals),
            "incomplete_total_fields": incomplete,
            "note": "A total is partial when its field appears in incomplete_total_fields.",
        }

    def compare(self, request: FoodComparisonRequest) -> dict[str, Any]:
        nutrition_key = "nutrition_per_100g" if request.basis == "per_100g" else "nutrition_per_serving"
        foods = []
        for food_id in request.food_ids:
            record = self.get_food(food_id)
            foods.append(
                {
                    "food_id": food_id,
                    "name": record["food"]["name"],
                    "serving": {
                        "description": record["food"]["standard_serving_description"],
                        "weight_g": record["food"]["standard_serving_weight_g"],
                    },
                    "nutrition": record[nutrition_key],
                    "confidence": record["data_quality"]["confidence"],
                    "is_estimated": record["data_quality"]["is_estimated"],
                }
            )
        return {"basis": request.basis, "foods": foods}

    @staticmethod
    def _nutrition_row(row: sqlite3.Row | None) -> dict[str, float | None]:
        if row is None:
            return {field: None for field in NUTRIENT_FIELDS}
        values = dict(row)
        values.pop("food_id", None)
        return values
