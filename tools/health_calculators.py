"""Deterministic, read-only health calculators for FitWhiz."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from fitwhiz.models.domain import ActivityLevel
from fitwhiz.tools import ToolAccess, ToolDefinition, ToolRegistry


Sex = Literal["female", "male"]
Goal = Literal["lose_weight", "maintain", "gain_weight"]

_ACTIVITY_MULTIPLIERS = {
    ActivityLevel.SEDENTARY: 1.2,
    ActivityLevel.LIGHT: 1.375,
    ActivityLevel.MODERATE: 1.55,
    ActivityLevel.VERY_ACTIVE: 1.725,
}


class BMIInput(BaseModel):
    weight_kg: float = Field(gt=0, le=500)
    height_cm: float = Field(gt=0, le=300)


class BMIOutput(BaseModel):
    bmi: float
    category: str
    note: str


class BMRInput(BaseModel):
    weight_kg: float = Field(gt=0, le=500)
    height_cm: float = Field(gt=0, le=300)
    age_years: int = Field(ge=18, le=120)
    sex: Sex


class BMROutput(BaseModel):
    bmr_calories_per_day: int
    formula: str
    note: str


class DailyCaloriesInput(BMRInput):
    activity_level: ActivityLevel
    goal: Goal = "maintain"


class DailyCaloriesOutput(BaseModel):
    bmr_calories_per_day: int
    maintenance_calories_per_day: int
    target_calories_per_day: int
    activity_multiplier: float
    goal: Goal
    note: str


class MacroTargetsInput(BaseModel):
    calories_per_day: int = Field(ge=800, le=10_000)
    weight_kg: float = Field(gt=0, le=500)
    goal: Goal = "maintain"


class MacroTargetsOutput(BaseModel):
    calories_per_day: int
    protein_g: int
    fat_g: int
    carbs_g: int
    protein_calories: int
    fat_calories: int
    carb_calories: int
    goal: Goal
    note: str


class HealthyWeightRangeInput(BaseModel):
    height_cm: float = Field(gt=0, le=300)


class HealthyWeightRangeOutput(BaseModel):
    min_weight_kg: float
    max_weight_kg: float
    bmi_range: str
    note: str


def _bmr(item: BMRInput) -> int:
    """Mifflin-St Jeor estimate for adult resting energy expenditure."""
    value = 10 * item.weight_kg + 6.25 * item.height_cm - 5 * item.age_years
    value += 5 if item.sex == "male" else -161
    return round(value)


def _bmi_category(bmi: float) -> str:
    if bmi < 18.5:
        return "underweight"
    if bmi < 25:
        return "healthy weight"
    if bmi < 30:
        return "overweight"
    return "obesity"


def calculate_bmi(item: BMIInput) -> BMIOutput:
    height_m = item.height_cm / 100
    bmi = round(item.weight_kg / (height_m * height_m), 1)
    return BMIOutput(
        bmi=bmi,
        category=_bmi_category(bmi),
        note="BMI is a screening estimate and does not measure body composition or health on its own.",
    )


def calculate_bmr(item: BMRInput) -> BMROutput:
    return BMROutput(
        bmr_calories_per_day=_bmr(item),
        formula="Mifflin-St Jeor",
        note="This estimates calories used at rest; daily needs are higher and depend on activity.",
    )


def calculate_daily_calories(item: DailyCaloriesInput) -> DailyCaloriesOutput:
    bmr = _bmr(item)
    maintenance = round(bmr * _ACTIVITY_MULTIPLIERS[item.activity_level])
    adjustment = {"lose_weight": -500, "maintain": 0, "gain_weight": 300}[item.goal]
    return DailyCaloriesOutput(
        bmr_calories_per_day=bmr,
        maintenance_calories_per_day=maintenance,
        target_calories_per_day=max(1_200, maintenance + adjustment),
        activity_multiplier=_ACTIVITY_MULTIPLIERS[item.activity_level],
        goal=item.goal,
        note="This is a starting estimate. Track results for 2–4 weeks and adjust with a qualified professional if needed.",
    )


def calculate_macro_targets(item: MacroTargetsInput) -> MacroTargetsOutput:
    protein_per_kg = {"lose_weight": 1.8, "maintain": 1.6, "gain_weight": 1.8}[item.goal]
    fat_ratio = {"lose_weight": 0.25, "maintain": 0.30, "gain_weight": 0.25}[item.goal]
    protein_g = round(item.weight_kg * protein_per_kg)
    fat_g = round(item.calories_per_day * fat_ratio / 9)
    carbs_g = max(0, round((item.calories_per_day - protein_g * 4 - fat_g * 9) / 4))
    return MacroTargetsOutput(
        calories_per_day=item.calories_per_day,
        protein_g=protein_g,
        fat_g=fat_g,
        carbs_g=carbs_g,
        protein_calories=protein_g * 4,
        fat_calories=fat_g * 9,
        carb_calories=carbs_g * 4,
        goal=item.goal,
        note="Targets are a practical starting point, not a medical prescription. Prioritize food quality, fiber, and dietary needs.",
    )


def calculate_healthy_weight_range(item: HealthyWeightRangeInput) -> HealthyWeightRangeOutput:
    height_m = item.height_cm / 100
    return HealthyWeightRangeOutput(
        min_weight_kg=round(18.5 * height_m * height_m, 1),
        max_weight_kg=round(24.9 * height_m * height_m, 1),
        bmi_range="18.5–24.9",
        note="This adult BMI reference range is a screening guide and may not suit every person or population.",
    )


def register_health_calculator_tools(registry: ToolRegistry) -> None:
    """Register deterministic health-estimation tools."""
    tools = (
        ("calculate_bmi", "Calculate adult BMI from height and weight, including its screening category.", BMIInput, BMIOutput, calculate_bmi),
        ("calculate_bmr", "Estimate adult basal metabolic rate with the Mifflin-St Jeor formula.", BMRInput, BMROutput, calculate_bmr),
        ("calculate_daily_calories", "Estimate adult daily maintenance calories and a calorie target for weight loss, maintenance, or gain.", DailyCaloriesInput, DailyCaloriesOutput, calculate_daily_calories),
        ("calculate_macro_targets", "Suggest a daily protein, fat, and carbohydrate target from calories, body weight, and goal.", MacroTargetsInput, MacroTargetsOutput, calculate_macro_targets),
        ("calculate_healthy_weight_range", "Calculate the adult body-weight range corresponding to a BMI of 18.5–24.9 for a given height.", HealthyWeightRangeInput, HealthyWeightRangeOutput, calculate_healthy_weight_range),
    )
    for name, description, input_model, output_model, handler in tools:
        registry.register(ToolDefinition(name=name, description=description, input_model=input_model, output_model=output_model, handler=handler, access=ToolAccess.READ))
