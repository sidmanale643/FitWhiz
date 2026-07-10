"""Conservative, on-demand plan drafting and bounded optimization."""

import json
from datetime import date, timedelta
from uuid import UUID

from fitwhiz.db.database import Database
from fitwhiz.models.domain import PendingTargetAction, PlanDraft, TargetDraft
from fitwhiz.services.safety import SafetyPolicy


class PlanningService:
    def __init__(self, database: Database, safety: SafetyPolicy | None = None) -> None:
        self.database, self.safety = database, safety or SafetyPolicy()

    def nutrition_plan(self, user_id: UUID, target: TargetDraft) -> PlanDraft:
        self.safety.validate_action(PendingTargetAction(draft=target))
        return PlanDraft(kind="nutrition", title="Nutrition plan", content={"calorie_target": target.calorie_target, "protein_target_g": target.protein_target_g, "estimate": True, "note": "Draft based on confirmed targets; confirm before saving."})

    def adjust_calories(self, user_id: UUID, current_target: int, adherence: float) -> PlanDraft:
        with self.database.transaction() as conn:
            rows=conn.execute("SELECT measured_on,values_json FROM measurements WHERE user_id=? ORDER BY measured_on",(str(user_id),)).fetchall()
        weights=[(date.fromisoformat(row["measured_on"]),json.loads(row["values_json"]).get("weight_kg")) for row in rows]
        weights=[item for item in weights if item[1] is not None]
        if len(weights)<4 or (weights[-1][0]-weights[0][0]).days<10: raise ValueError("Need four weight measurements spanning at least ten days before adjusting calories.")
        if adherence<0.8: raise ValueError("Nutrition adherence is below 80%; do not adjust targets yet.")
        change=-0.10 if weights[-1][1] >= weights[0][1] else 0.10
        calories=round(current_target*(1+change))
        return PlanDraft(kind="nutrition",title="Adjusted nutrition plan",content={"calorie_target":calories,"adjustment_percent":change*100,"estimate":False,"note":"Draft adjustment capped at 10%; confirm before saving."})

    def workout_progression(self, user_id: UUID, exercise_name: str, current_load_kg: float, increment_kg: float = 2.5, symptoms: str = "") -> PlanDraft:
        if self.safety.assess_text(symptoms): raise ValueError("Symptoms require professional support; ordinary workout optimization is unavailable.")
        with self.database.transaction() as conn:
            count=conn.execute("SELECT COUNT(*) count FROM workout_exercises WHERE user_id=? AND exercise_name=? AND weight_kg>=?",(str(user_id),exercise_name,current_load_kg)).fetchone()["count"]
        if count<2: raise ValueError("Two successful sessions are required before progressing load.")
        return PlanDraft(kind="workout",title="Workout progression",content={"exercise":exercise_name,"next_load_kg":current_load_kg+increment_kg,"increment_kg":increment_kg,"note":"Draft progression; confirm before saving."})
