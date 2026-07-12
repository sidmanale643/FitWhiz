"""Direct, user-confirmed food and workout logging endpoints."""

import json
import logging
from datetime import UTC, datetime, time, timedelta

from fastapi import APIRouter, HTTPException, Request

from fitwhiz.api.chat import LOCAL_USER_ID
from fitwhiz.models.api import CreatedEntryResponse, DashboardResponse, ManualMealRequest, ManualWorkoutRequest
from fitwhiz.services.food import FoodService
from fitwhiz.services.workouts import WorkoutService

router = APIRouter(prefix="/v1", tags=["logs"])
logger = logging.getLogger(__name__)


@router.post("/meals", response_model=CreatedEntryResponse, status_code=201)
def create_meal(payload: ManualMealRequest, request: Request) -> CreatedEntryResponse:
    try:
        entry_id = FoodService(request.app.state.database, request.app.state.nutrition_store).log_catalog_meal(
            LOCAL_USER_ID,
            food_id=payload.food_id,
            quantity=payload.quantity,
            unit=payload.unit,
            meal_type=payload.meal_type,
            eaten_at=payload.eaten_at,
        )
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except LookupError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    logger.info("meal_created entry_id=%s", entry_id)
    return CreatedEntryResponse(id=entry_id)


@router.post("/workouts", response_model=CreatedEntryResponse, status_code=201)
def create_workout(payload: ManualWorkoutRequest, request: Request) -> CreatedEntryResponse:
    try:
        workout_id = WorkoutService(request.app.state.database, request.app.state.exercise_catalog).log(LOCAL_USER_ID, payload)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (LookupError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    logger.info("workout_created workout_id=%s", workout_id)
    return CreatedEntryResponse(id=workout_id)


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard(request: Request) -> DashboardResponse:
    timezone = request.app.state.settings.timezone_info()
    now = datetime.now(timezone)
    start = datetime.combine(now.date(), time.min, tzinfo=timezone)
    end = start + timedelta(days=1)
    week_start = start - timedelta(days=6)
    start_utc = start.astimezone(UTC)
    end_utc = end.astimezone(UTC)
    week_start_utc = week_start.astimezone(UTC)
    totals = {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}
    with request.app.state.database.transaction() as conn:
        meal_rows = conn.execute(
            "SELECT id,food_name,meal_type,quantity,unit,nutrition_snapshot_json,eaten_at "
            "FROM meal_entries WHERE user_id=? AND eaten_at>=? ORDER BY eaten_at DESC",
            (str(LOCAL_USER_ID), week_start_utc.isoformat()),
        ).fetchall()
        recent_meals = []
        weekly_by_date = {
            (week_start + timedelta(days=offset)).date().isoformat(): {
                "calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0
            }
            for offset in range(7)
        }
        for row in meal_rows:
            nutrition = json.loads(row["nutrition_snapshot_json"])
            item = {"id": row["id"], "name": row["food_name"] or "Meal", "meal_type": row["meal_type"], "quantity": row["quantity"], "unit": row["unit"], "nutrition": nutrition, "eaten_at": row["eaten_at"]}
            recent_meals.append(item)
            eaten_at = datetime.fromisoformat(row["eaten_at"]).astimezone(timezone)
            day = eaten_at.date().isoformat()
            if day in weekly_by_date:
                for key in totals:
                    weekly_by_date[day][key] += float(nutrition.get(key, 0))

        today_key = start.date().isoformat()
        totals = weekly_by_date[today_key]
        meals = [item for item in recent_meals if datetime.fromisoformat(str(item["eaten_at"])).astimezone(timezone).date().isoformat() == today_key]

        prev_week_start = week_start - timedelta(days=7)
        prev_week_start_utc = prev_week_start.astimezone(UTC)
        workout_rows = conn.execute(
            "SELECT w.id,w.name,w.started_at,w.completed_at,w.notes,COUNT(we.id) exercise_count,"
            "COALESCE(SUM(we.duration_seconds),0) training_seconds,"
            "COALESCE(SUM(we.sets * COALESCE(we.reps,0) * COALESCE(we.weight_kg,0)),0) volume_kg "
            "FROM workouts w LEFT JOIN workout_exercises we ON we.workout_id=w.id "
            "WHERE w.user_id=? AND w.started_at>=? GROUP BY w.id ORDER BY w.started_at DESC LIMIT 80",
            (str(LOCAL_USER_ID), prev_week_start_utc.isoformat()),
        ).fetchall()
        all_workouts = [dict(row) for row in workout_rows]
        recent_workouts = [
            item
            for item in all_workouts
            if item["started_at"]
            and datetime.fromisoformat(item["started_at"]).astimezone(timezone) >= week_start
        ]
        previous_week_workouts = [
            item
            for item in all_workouts
            if item["started_at"]
            and week_start
            > datetime.fromisoformat(item["started_at"]).astimezone(timezone)
            >= prev_week_start
        ]
        workouts = [
            item
            for item in recent_workouts
            if item["started_at"]
            and datetime.fromisoformat(item["started_at"]).astimezone(timezone).date().isoformat() == today_key
        ]
        workout_ids = [str(item["id"]) for item in all_workouts]
        exercises_by_workout: dict[str, list[dict[str, object]]] = {wid: [] for wid in workout_ids}
        if workout_ids:
            placeholders = ",".join("?" for _ in workout_ids)
            exercise_rows = conn.execute(
                f"SELECT workout_id,exercise_name,sets,reps,weight_kg,duration_seconds,catalog_exercise_id "
                f"FROM workout_exercises WHERE user_id=? AND workout_id IN ({placeholders}) "
                f"ORDER BY rowid",
                (str(LOCAL_USER_ID), *workout_ids),
            ).fetchall()
            for row in exercise_rows:
                exercises_by_workout.setdefault(str(row["workout_id"]), []).append(
                    {
                        "exercise_name": row["exercise_name"],
                        "sets": row["sets"],
                        "reps": row["reps"],
                        "weight_kg": row["weight_kg"],
                        "duration_seconds": row["duration_seconds"],
                        "catalog_exercise_id": row["catalog_exercise_id"],
                        "volume_kg": float(row["sets"] or 0)
                        * float(row["reps"] or 0)
                        * float(row["weight_kg"] or 0),
                    }
                )
        for item in all_workouts:
            item["exercises"] = exercises_by_workout.get(str(item["id"]), [])
        target_row = conn.execute("SELECT values_json FROM targets WHERE user_id=? AND active=1", (str(LOCAL_USER_ID),)).fetchone()
        profile_row = conn.execute("SELECT profile_json FROM users WHERE id=?", (str(LOCAL_USER_ID),)).fetchone()
        weight_row = conn.execute("SELECT values_json FROM measurements WHERE user_id=? ORDER BY measured_on DESC,created_at DESC LIMIT 1", (str(LOCAL_USER_ID),)).fetchone()

    profile = json.loads(profile_row["profile_json"]) if profile_row and profile_row["profile_json"] != "{}" else None
    latest_measurement = json.loads(weight_row["values_json"]) if weight_row else {}
    return DashboardResponse(
        meals=meals,
        workouts=workouts,
        totals=totals,
        target=json.loads(target_row["values_json"]) if target_row else None,
        profile=profile,
        latest_weight_kg=latest_measurement.get("weight_kg"),
        weekly_nutrition=[{"date": day, **values} for day, values in weekly_by_date.items()],
        recent_meals=recent_meals,
        recent_workouts=recent_workouts,
        weekly_workout_count=len(recent_workouts),
        weekly_training_seconds=sum(int(item["training_seconds"]) for item in recent_workouts),
        weekly_volume_kg=sum(float(item["volume_kg"]) for item in recent_workouts),
        previous_weekly_volume_kg=sum(float(item["volume_kg"]) for item in previous_week_workouts),
    )
