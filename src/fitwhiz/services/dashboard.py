"""User-scoped progress summaries shared by HTTP and Telegram surfaces."""

import json
from datetime import UTC, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fitwhiz.db import Database


class DashboardService:
    def __init__(self, database: Database, timezone: ZoneInfo) -> None:
        self.database = database
        self.timezone = timezone

    def summary(self, user_id: UUID) -> dict[str, object]:
        local_now = datetime.now(self.timezone)
        local_start = datetime.combine(local_now.date(), time.min, tzinfo=self.timezone)
        local_end = local_start + timedelta(days=1)
        week_start = local_start - timedelta(days=6)
        with self.database.transaction() as conn:
            meals = conn.execute(
                "SELECT food_name,meal_type,nutrition_snapshot_json,eaten_at FROM meal_entries WHERE user_id=? AND eaten_at>=? AND eaten_at<? ORDER BY eaten_at DESC",
                (str(user_id), local_start.astimezone(UTC).isoformat(), local_end.astimezone(UTC).isoformat()),
            ).fetchall()
            workouts = conn.execute(
                "SELECT id,name,started_at,completed_at FROM workouts WHERE user_id=? AND started_at>=? AND started_at<? ORDER BY started_at DESC",
                (str(user_id), local_start.astimezone(UTC).isoformat(), local_end.astimezone(UTC).isoformat()),
            ).fetchall()
            target = conn.execute("SELECT values_json FROM targets WHERE user_id=? AND active=1", (str(user_id),)).fetchone()
            weekly_meals = conn.execute(
                "SELECT nutrition_snapshot_json FROM meal_entries WHERE user_id=? AND eaten_at>=? AND eaten_at<?",
                (str(user_id), week_start.astimezone(UTC).isoformat(), local_end.astimezone(UTC).isoformat()),
            ).fetchall()
        totals = {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}
        for row in meals:
            nutrition = json.loads(row["nutrition_snapshot_json"])
            for key in totals:
                totals[key] += float(nutrition.get(key, 0.0))
        weekly_calories = sum(float(json.loads(row["nutrition_snapshot_json"]).get("calories", 0.0)) for row in weekly_meals)
        return {
            "date": local_start.date().isoformat(),
            "totals": totals,
            "target": json.loads(target["values_json"]) if target else None,
            "meal_count": len(meals),
            "workout_count": len(workouts),
            "weekly_calories": weekly_calories,
        }

    def today_message(self, user_id: UUID) -> str:
        item = self.summary(user_id)
        totals = item["totals"]
        target = item["target"] or {}
        calorie_target = target.get("calorie_target")
        calories = totals["calories"]
        calorie_line = f"{calories:.0f} kcal" + (f" / {float(calorie_target):.0f} kcal target" if calorie_target is not None else "")
        return (
            f"Today ({item['date']})\n"
            f"Meals: {item['meal_count']} • Workouts: {item['workout_count']}\n"
            f"Calories: {calorie_line}\n"
            f"Protein: {totals['protein_g']:.0f}g • Carbs: {totals['carbs_g']:.0f}g • Fat: {totals['fat_g']:.0f}g"
        )
