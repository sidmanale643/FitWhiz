"""Profile persistence and deterministic daily target calculations."""

import json
import logging
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.models.api import ProfileSetupRequest, ProfileTargetsResponse
from fitwhiz.models.domain import ProfileDraft, TargetDraft
from tools.health_calculators import (
    BMIInput,
    DailyCaloriesInput,
    MacroTargetsInput,
    calculate_bmi,
    calculate_daily_calories,
    calculate_macro_targets,
)

logger = logging.getLogger(__name__)

KCAL_PER_KG = 7_700
MINIMUM_DAILY_CALORIES = 1_200


class ProfileTargetService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def save(self, user_id: UUID, setup: ProfileSetupRequest) -> ProfileTargetsResponse:
        profile, result, target = self.prepare(setup)
        now = datetime.now(UTC).isoformat()
        with self.database.transaction() as conn:
            conn.execute(
                "INSERT INTO users(id,profile_json,display_name,created_at) VALUES (?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET profile_json=excluded.profile_json,display_name=excluded.display_name",
                (str(user_id), profile.model_dump_json(), profile.display_name, now),
            )
            conn.execute("UPDATE targets SET active=0 WHERE user_id=? AND active=1", (str(user_id),))
            conn.execute(
                "INSERT INTO targets(id,user_id,values_json,active,created_at) VALUES (?,?,?,?,?)",
                (str(uuid4()), str(user_id), target.model_dump_json(), 1, now),
            )
            conn.execute(
                "INSERT INTO measurements(id,user_id,measured_on,values_json,created_at) VALUES (?,?,?,?,?)",
                (
                    str(uuid4()),
                    str(user_id),
                    date.today().isoformat(),
                    json.dumps({"measured_on": date.today().isoformat(), "weight_kg": profile.current_weight_kg}),
                    now,
                ),
            )
        logger.info(
            "profile_targets_saved user_id=%s weekly_change_kg=%s target_calories=%d",
            user_id,
            profile.weekly_weight_change_kg,
            result.target_calories,
        )
        return result

    def prepare(self, setup: ProfileSetupRequest) -> tuple[ProfileDraft, ProfileTargetsResponse, TargetDraft]:
        """Validate a profile and calculate its target without writing any user data."""
        profile = ProfileDraft(**setup.model_dump())
        result = self.calculate(profile)
        target = self.target_for(profile, result)
        return profile, result, target

    @staticmethod
    def target_for(profile: ProfileDraft, result: ProfileTargetsResponse) -> TargetDraft:
        return TargetDraft(
            calorie_target=result.target_calories,
            protein_target_g=result.protein_g,
            carbs_target_g=result.carbs_g,
            fat_target_g=result.fat_g,
            maintenance_calories=result.maintenance_calories,
            weekly_weight_change_kg=profile.weekly_weight_change_kg,
            weight_target_kg=profile.goal_weight_kg,
        )

    def get(self, user_id: UUID) -> ProfileTargetsResponse | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT profile_json FROM users WHERE id=?", (str(user_id),)).fetchone()
        if row is None or row["profile_json"] == "{}":
            return None
        return self.calculate(ProfileDraft.model_validate_json(row["profile_json"]))

    @staticmethod
    def calculate(profile: ProfileDraft) -> ProfileTargetsResponse:
        if None in (profile.age_years, profile.calculation_sex, profile.height_cm, profile.current_weight_kg, profile.activity_level):
            raise ValueError("Age, calculation sex, height, weight, and activity level are required.")

        bmi = calculate_bmi(BMIInput(weight_kg=profile.current_weight_kg, height_cm=profile.height_cm))
        maintenance = calculate_daily_calories(
            DailyCaloriesInput(
                weight_kg=profile.current_weight_kg,
                height_cm=profile.height_cm,
                age_years=profile.age_years,
                sex=profile.calculation_sex,
                activity_level=profile.activity_level,
                goal="maintain",
            )
        )
        calorie_adjustment = round(profile.weekly_weight_change_kg * KCAL_PER_KG / 7)
        unbounded_target = maintenance.maintenance_calories_per_day + calorie_adjustment
        target_calories = max(MINIMUM_DAILY_CALORIES, unbounded_target)
        goal = "lose_weight" if profile.weekly_weight_change_kg < 0 else "gain_weight" if profile.weekly_weight_change_kg > 0 else "maintain"
        macros = calculate_macro_targets(
            MacroTargetsInput(calories_per_day=target_calories, weight_kg=profile.current_weight_kg, goal=goal)
        )
        floor_applied = target_calories != unbounded_target
        note = (
            "The requested loss rate would put the estimate below 1,200 kcal, so the calorie floor was applied. "
            if floor_applied
            else ""
        ) + "These are starting estimates. Review progress, energy, and recovery after 2–4 weeks."
        return ProfileTargetsResponse(
            profile=profile,
            bmi=bmi.bmi,
            bmi_category=bmi.category,
            bmr_calories=maintenance.bmr_calories_per_day,
            maintenance_calories=maintenance.maintenance_calories_per_day,
            calorie_adjustment=target_calories - maintenance.maintenance_calories_per_day,
            target_calories=target_calories,
            protein_g=macros.protein_g,
            carbs_g=macros.carbs_g,
            fat_g=macros.fat_g,
            calorie_floor_applied=floor_applied,
            note=note,
        )
