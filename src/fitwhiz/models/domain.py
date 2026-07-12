"""Pydantic domain contracts shared across FitWhiz boundaries."""

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat


class MealType(StrEnum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"


class ActivityLevel(StrEnum):
    SEDENTARY = "sedentary"
    LIGHT = "light"
    MODERATE = "moderate"
    VERY_ACTIVE = "very_active"


class Nutrition(BaseModel):
    calories: float = Field(ge=0)
    protein_g: float = Field(ge=0)
    carbs_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    fiber_g: float | None = Field(default=None, ge=0)


class FoodDraft(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: PositiveFloat
    unit: str = Field(min_length=1, max_length=30)
    nutrition: Nutrition
    meal_type: MealType | None = None
    eaten_at: datetime | None = None


class WorkoutExerciseDraft(BaseModel):
    exercise_name: str = Field(min_length=1, max_length=200)
    catalog_exercise_id: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^[0-9]+$")
    sets: int = Field(ge=1, le=100)
    reps: int | None = Field(default=None, ge=1, le=1000)
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = Field(default=None, ge=1)


class WorkoutDraft(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    exercises: list[WorkoutExerciseDraft] = Field(min_length=1)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class WorkoutTemplateDraft(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    exercises: list[WorkoutExerciseDraft] = Field(min_length=1, max_length=50)
    notes: str | None = Field(default=None, max_length=2000)


class MealPlanItemDraft(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    meal_type: MealType
    quantity: PositiveFloat
    unit: str = Field(min_length=1, max_length=30)
    nutrition: Nutrition


class MealPlanTemplateDraft(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    meals: list[MealPlanItemDraft] = Field(min_length=1, max_length=50)
    notes: str | None = Field(default=None, max_length=2000)


class MeasurementDraft(BaseModel):
    measured_on: date
    weight_kg: float | None = Field(default=None, gt=0, le=1000)
    body_fat_percent: float | None = Field(default=None, ge=0, le=100)
    waist_cm: float | None = Field(default=None, gt=0, le=500)


class TargetDraft(BaseModel):
    calorie_target: int | None = Field(default=None, ge=0)
    protein_target_g: float | None = Field(default=None, ge=0)
    carbs_target_g: float | None = Field(default=None, ge=0)
    fat_target_g: float | None = Field(default=None, ge=0)
    maintenance_calories: int | None = Field(default=None, ge=0)
    weekly_weight_change_kg: float | None = Field(default=None, ge=-0.5, le=0.5)
    weight_target_kg: float | None = Field(default=None, gt=0)
    target_date: date | None = None


class PlanDraft(BaseModel):
    kind: Literal["nutrition", "workout"]
    title: str = Field(min_length=1, max_length=200)
    content: dict[str, object]


class ProfileDraft(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    age_years: int | None = Field(default=None, ge=18, le=120)
    calculation_sex: Literal["female", "male"] | None = None
    height_cm: float | None = Field(default=None, gt=0, le=300)
    current_weight_kg: float | None = Field(default=None, gt=0, le=500)
    goal_weight_kg: float | None = Field(default=None, gt=0, le=500)
    weekly_weight_change_kg: float = Field(default=0, ge=-0.5, le=0.5)
    main_goal: str | None = Field(default=None, max_length=100)
    activity_level: ActivityLevel | None = None
    dietary_preferences: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    injuries: list[str] = Field(default_factory=list)
    equipment: list[str] = Field(default_factory=list)


class ToolCall(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1)
    arguments: dict[str, object] = Field(default_factory=dict)


class FoodPendingAction(BaseModel):
    kind: Literal["food"] = "food"
    draft: FoodDraft


class WorkoutPendingAction(BaseModel):
    kind: Literal["workout"] = "workout"
    draft: WorkoutDraft


class MeasurementPendingAction(BaseModel):
    kind: Literal["measurement"] = "measurement"
    draft: MeasurementDraft


class PendingTargetAction(BaseModel):
    kind: Literal["target"] = "target"
    draft: TargetDraft


class ProfilePendingAction(BaseModel):
    kind: Literal["profile"] = "profile"
    draft: ProfileDraft


class ProfileSetupPendingAction(BaseModel):
    """An atomic profile, target, and initial-weight update."""

    kind: Literal["profile_setup"] = "profile_setup"
    profile: ProfileDraft
    target: TargetDraft
    measured_on: date


class PlanPendingAction(BaseModel):
    kind: Literal["plan"] = "plan"
    draft: PlanDraft


PendingAction = Annotated[
    FoodPendingAction | WorkoutPendingAction | MeasurementPendingAction | PendingTargetAction | ProfilePendingAction | ProfileSetupPendingAction | PlanPendingAction,
    Field(discriminator="kind"),
]


class Plan(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    kind: Literal["nutrition", "workout"]
    title: str
    content: str
    created_at: datetime


class PersistedModel(BaseModel):
    """Base for repository output models, deliberately separate from API drafts."""

    model_config = ConfigDict(from_attributes=True)
    id: UUID
    user_id: UUID
    created_at: datetime
