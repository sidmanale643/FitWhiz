"""FastAPI application factory."""

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from fitwhiz.api.health import router as health_router
from fitwhiz.api.chat import router as chat_router
from fitwhiz.api.exercises import router as exercises_router
from fitwhiz.api.foods import router as foods_router
from fitwhiz.api.logs import router as logs_router
from fitwhiz.api.profile import router as profile_router
from fitwhiz.api.templates import router as templates_router
from fitwhiz.agent import FitWhizAgent
from fitwhiz.config import get_settings
from fitwhiz.db import Database
from fitwhiz.llm import OpenRouterLLMService
from fitwhiz.logging import configure_logging
from fitwhiz.services.confirmation import ConfirmationEngine
from fitwhiz.services.exercise_catalog import ExerciseCatalogStore
from fitwhiz.services.food_catalog import FoodCatalogStore
from fitwhiz.tools import ToolRegistry, register_action_tools, register_question_tools
from tools.health_calculators import register_health_calculator_tools
from tools.nutrition import register_nutrition_tools
from tools.nutrition_store import NutritionStore

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "application_starting environment=%s model=%s database=%s",
        settings.environment,
        settings.openrouter_model,
        Path(settings.database_path).name,
    )
    app = FastAPI(title=settings.app_name)
    database = Database(settings.database_path)
    database.migrate()
    exercise_catalog = ExerciseCatalogStore(settings.exercise_database_path, settings.exercise_media_path)
    food_catalog = FoodCatalogStore(NutritionStore(settings.nutrition_database_path))
    registry = ToolRegistry()
    register_question_tools(registry)
    register_action_tools(registry)
    register_nutrition_tools(registry, settings.nutrition_database_path)
    register_health_calculator_tools(registry)
    logger.info("agent_tools_registered count=%d", len(registry.list()))
    app.state.database = database
    app.state.exercise_catalog = exercise_catalog
    app.state.food_catalog = food_catalog
    app.state.agent = FitWhizAgent(database, OpenRouterLLMService(settings), registry, ConfirmationEngine(database, exercise_catalog=exercise_catalog))
    app.include_router(health_router)
    app.include_router(chat_router)
    app.include_router(exercises_router)
    app.include_router(foods_router)
    app.include_router(logs_router)
    app.include_router(profile_router)
    app.include_router(templates_router)

    frontend_dir = Path(__file__).parent / "frontend"
    app.mount("/assets", StaticFiles(directory=frontend_dir / "assets"), name="assets")
    app.mount("/exercise-media", StaticFiles(directory=exercise_catalog.media_path, check_dir=False), name="exercise-media")

    @app.get("/", include_in_schema=False)
    def frontend() -> FileResponse:
        return FileResponse(frontend_dir / "index.html")

    return app


app = create_app()
