"""Public HTTP API contracts."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from fitwhiz.models.domain import (
    ActivityLevel,
    FoodDraft,
    MealType,
    MealPlanTemplateDraft,
    PendingAction,
    ProfileDraft,
    WorkoutDraft,
    WorkoutTemplateDraft,
)
from fitwhiz.tools.questions import AskUserQuestionOutput


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10_000)
    user_id: UUID = Field(default_factory=uuid4)
    session_id: UUID | None = None
    client_message_id: str | None = Field(default=None, max_length=200)


class ChatResponse(BaseModel):
    session_id: UUID
    message: str
    question: AskUserQuestionOutput | None = Field(
        default=None,
        description="Structured answer controls for the question currently waiting for the user.",
    )
    pending_action: PendingAction | None = None
    tool_calls: list[str] = Field(default_factory=list)
    data_changed: bool = False


class ChatMessageResponse(BaseModel):
    role: str
    content: str
    created_at: datetime


class ChatSessionSummaryResponse(BaseModel):
    id: UUID
    title: str
    preview: str
    created_at: datetime
    updated_at: datetime
    message_count: int


class ChatSessionCollectionResponse(BaseModel):
    sessions: list[ChatSessionSummaryResponse] = Field(default_factory=list)


class ChatSessionDetailResponse(BaseModel):
    id: UUID
    messages: list[ChatMessageResponse] = Field(default_factory=list)


class CreatedEntryResponse(BaseModel):
    id: UUID


class FoodNutritionResponse(BaseModel):
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float


class FoodSearchItemResponse(BaseModel):
    id: str | None = None
    name: str
    category: str | None = None
    serving_description: str
    serving_weight_g: float | None = None
    nutrition: FoodNutritionResponse
    quantity: float
    unit: str
    usage_count: int = 0
    last_used_at: datetime | None = None
    source: Literal["catalog", "history"]


class FoodSearchResponse(BaseModel):
    query: str
    count: int
    foods: list[FoodSearchItemResponse]


class ExercisePerformanceResponse(BaseModel):
    sets: int
    reps: int | None = None
    weight_kg: float | None = None
    duration_seconds: int | None = None


class ExerciseSearchItemResponse(BaseModel):
    id: str | None = None
    name: str
    body_part: str | None = None
    equipment: str | None = None
    target: str | None = None
    thumbnail_url: str | None = None
    usage_count: int = 0
    last_used_at: datetime | None = None
    last_performance: ExercisePerformanceResponse | None = None
    source: Literal["catalog", "history"]


class ExerciseSearchResponse(BaseModel):
    query: str
    count: int
    exercises: list[ExerciseSearchItemResponse]


class ExerciseDetailResponse(BaseModel):
    id: str
    name: str
    body_part: str
    equipment: str
    target: str
    muscle_group: str
    secondary_muscles: list[str]
    instructions: str
    instruction_steps: list[str]
    thumbnail_url: str | None = None
    gif_url: str | None = None
    attribution: str


class TemplateResponse(BaseModel):
    id: UUID
    kind: Literal["workout", "meal_plan"]
    name: str
    content: dict[str, object]
    created_at: datetime
    updated_at: datetime


class TemplateCollectionResponse(BaseModel):
    workouts: list[TemplateResponse] = Field(default_factory=list)
    meal_plans: list[TemplateResponse] = Field(default_factory=list)


CustomWorkoutTemplateRequest = WorkoutTemplateDraft
CustomMealPlanTemplateRequest = MealPlanTemplateDraft


class DashboardResponse(BaseModel):
    meals: list[dict[str, object]]
    workouts: list[dict[str, object]]
    totals: dict[str, float]
    target: dict[str, object] | None = None
    profile: dict[str, object] | None = None
    latest_weight_kg: float | None = None
    weekly_nutrition: list[dict[str, object]] = Field(default_factory=list)
    recent_meals: list[dict[str, object]] = Field(default_factory=list)
    recent_workouts: list[dict[str, object]] = Field(default_factory=list)
    weekly_workout_count: int = 0
    weekly_training_seconds: int = 0
    weekly_volume_kg: float = 0
    previous_weekly_volume_kg: float = 0


class ProfileSetupRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    age_years: int = Field(ge=18, le=120)
    calculation_sex: Literal["female", "male"]
    height_cm: float = Field(gt=0, le=300)
    current_weight_kg: float = Field(gt=0, le=500)
    goal_weight_kg: float | None = Field(default=None, gt=0, le=500)
    weekly_weight_change_kg: float = Field(ge=-0.5, le=0.5, multiple_of=0.25)
    main_goal: str = Field(min_length=1, max_length=100)
    activity_level: ActivityLevel
    dietary_preferences: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    injuries: list[str] = Field(default_factory=list)
    equipment: list[str] = Field(default_factory=list)


class ProfileTargetsResponse(BaseModel):
    profile: ProfileDraft
    bmi: float
    bmi_category: str
    bmr_calories: int
    maintenance_calories: int
    calorie_adjustment: int
    target_calories: int
    protein_g: int
    carbs_g: int
    fat_g: int
    calorie_floor_applied: bool
    note: str


class MemoryEditRequest(BaseModel):
    statement: str = Field(min_length=1, max_length=500)
    category: Literal[
        "goals", "food_preferences", "workout_preferences", "constraints",
        "recurring_difficulties", "successful_strategies", "current_experiments", "uncertain",
    ]
    version: int = Field(ge=1)


class MemoryVersionRequest(BaseModel):
    version: int = Field(ge=1)


class ManualMealRequest(BaseModel):
    """A catalog-backed meal entry whose nutrition is calculated server-side."""

    model_config = ConfigDict(extra="forbid")

    food_id: str = Field(min_length=1, max_length=200)
    quantity: Annotated[float, Field(gt=0, le=100_000)]
    unit: Literal["g", "serving"] = "serving"
    meal_type: MealType | None = None
    eaten_at: datetime | None = None


ManualWorkoutRequest = WorkoutDraft


class ConfirmPendingActionRequest(BaseModel):
    action_id: UUID
    confirmed: bool


class SessionResponse(BaseModel):
    id: UUID
    user_id: UUID
    created_at: datetime


class ValidationErrorDetail(BaseModel):
    code: Literal["validation_error"] = "validation_error"
    message: str
    field: str | None = None


class ConfigurationErrorDetail(BaseModel):
    code: Literal["configuration_error"] = "configuration_error"
    message: str


class NotFoundErrorDetail(BaseModel):
    code: Literal["not_found"] = "not_found"
    message: str


ErrorDetail = Annotated[
    ValidationErrorDetail | ConfigurationErrorDetail | NotFoundErrorDetail,
    Field(discriminator="code"),
]


class ErrorResponse(BaseModel):
    error: ErrorDetail
