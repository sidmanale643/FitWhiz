"""FitWhiz tool definitions backed by the persistent Indian nutrition dataset."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from fitwhiz.tools import ToolAccess, ToolDefinition, ToolRegistry
from tools.nutrition_store import FoodComparisonRequest, MealRequest, NutritionStore


class SearchFoodsInput(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=10, ge=1, le=25)


class FoodIdInput(BaseModel):
    food_id: str = Field(min_length=1, max_length=200)


class EmptyInput(BaseModel):
    pass


class SearchFoodsOutput(BaseModel):
    query: str
    category: str | None
    count: int
    foods: list[dict[str, Any]]


class FoodDetailsOutput(BaseModel):
    food: dict[str, Any]
    nutrition_per_100g: dict[str, float | None]
    nutrition_per_serving: dict[str, float | None]
    recipe_ingredients: list[dict[str, Any]]
    data_quality: dict[str, Any]
    sources: list[dict[str, Any]]


class MealNutritionOutput(BaseModel):
    items: list[dict[str, Any]]
    totals: dict[str, float]
    incomplete_total_fields: list[str]
    note: str


class FoodComparisonOutput(BaseModel):
    basis: str
    foods: list[dict[str, Any]]


class CategoriesOutput(BaseModel):
    categories: list[dict[str, Any]]
    total_foods: int


class DatasetStatusOutput(BaseModel):
    database_path: str
    version: dict[str, Any] | None
    confidence_counts: list[dict[str, Any]]


def register_nutrition_tools(registry: ToolRegistry, database_path: str | Path) -> None:
    """Register all read-only nutrition tools on a FitWhiz registry."""
    store = NutritionStore(database_path)

    registry.register(
        ToolDefinition(
            name="search_indian_foods",
            description=(
                "Search the persistent Indian food dataset by name, alias, or ID. "
                "Call this before exact lookup when the user's food is ambiguous."
            ),
            input_model=SearchFoodsInput,
            output_model=SearchFoodsOutput,
            handler=lambda item: store.search(item.query, item.category, item.limit),
            access=ToolAccess.READ,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_indian_food_nutrition",
            description=(
                "Get serving sizes, per-100g and per-serving nutrients, recipe details, "
                "quality flags, and sources for one exact dataset food ID."
            ),
            input_model=FoodIdInput,
            output_model=FoodDetailsOutput,
            handler=lambda item: store.get_food(item.food_id),
            access=ToolAccess.READ,
        )
    )
    registry.register(
        ToolDefinition(
            name="calculate_indian_meal_nutrition",
            description=(
                "Calculate total nutrition for foods expressed in grams or standard servings. "
                "Fields listed as incomplete totals must be described as partial."
            ),
            input_model=MealRequest,
            output_model=MealNutritionOutput,
            handler=store.calculate_meal,
            access=ToolAccess.READ,
        )
    )
    registry.register(
        ToolDefinition(
            name="compare_indian_foods",
            description="Compare 2 to 10 exact dataset foods per 100g or per standard serving.",
            input_model=FoodComparisonRequest,
            output_model=FoodComparisonOutput,
            handler=store.compare,
            access=ToolAccess.READ,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_indian_food_categories",
            description="List available Indian food categories and the number of records in each.",
            input_model=EmptyInput,
            output_model=CategoriesOutput,
            handler=lambda _: store.categories(),
            access=ToolAccess.READ,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_nutrition_dataset_status",
            description="Inspect the loaded nutrition dataset version, size, and confidence distribution.",
            input_model=EmptyInput,
            output_model=DatasetStatusOutput,
            handler=lambda _: store.status(),
            access=ToolAccess.READ,
        )
    )
