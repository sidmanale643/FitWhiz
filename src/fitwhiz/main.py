"""FastAPI application factory."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from fitwhiz.api.health import router as health_router
from fitwhiz.api.chat import router as chat_router
from fitwhiz.api.exercises import router as exercises_router
from fitwhiz.api.foods import router as foods_router
from fitwhiz.api.logs import router as logs_router
from fitwhiz.api.memories import router as memories_router
from fitwhiz.api.profile import router as profile_router
from fitwhiz.api.templates import router as templates_router
from fitwhiz.api.telegram import router as telegram_router
from fitwhiz.agent import FitWhizAgent
from fitwhiz.config import get_settings
from fitwhiz.db import Database
from fitwhiz.llm import OpenRouterLLMService
from fitwhiz.memory import NullMemoryService, SupermemoryService
from fitwhiz.memory.ledger import MemoryLedger
from fitwhiz.memory.local_server import LocalSupermemoryServer
from fitwhiz.logging import configure_logging
from fitwhiz.services.confirmation import ConfirmationEngine
from fitwhiz.services.exercise_catalog import ExerciseCatalogStore
from fitwhiz.services.food_catalog import FoodCatalogStore
from fitwhiz.telegram import TelegramService
from fitwhiz.tools import ToolRegistry, register_action_tools, register_memory_tools, register_question_tools
from tools.health_calculators import register_health_calculator_tools
from tools.math_operations import register_math_tools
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
    database = Database(settings.database_path)
    database.migrate()
    if settings.memory_enabled:
        supermemory_base_url, supermemory_api_key = settings.require_supermemory()
        memory = SupermemoryService(
            database,
            base_url=supermemory_base_url,
            api_key=supermemory_api_key,
            timeout_seconds=settings.supermemory_timeout_seconds,
            search_threshold=settings.supermemory_search_threshold,
            max_results=settings.supermemory_max_results,
        )
    else:
        memory = NullMemoryService()

    local_supermemory = LocalSupermemoryServer(settings) if settings.memory_enabled else None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if local_supermemory:
            await local_supermemory.start()
        await memory.start()
        try:
            yield
        finally:
            await memory.close()
            if local_supermemory:
                await local_supermemory.stop()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.settings = settings
    exercise_catalog = ExerciseCatalogStore(
        settings.exercise_database_path,
        settings.exercise_media_path,
        cdn_url=settings.exercise_media_cdn_url,
        supabase_cdn_url=settings.supabase_media_cdn(),
    )
    nutrition_store = NutritionStore(settings.nutrition_database_path)
    food_catalog = FoodCatalogStore(nutrition_store)
    registry = ToolRegistry()
    register_question_tools(registry)
    register_action_tools(registry)
    if settings.memory_enabled:
        register_memory_tools(registry)
    register_nutrition_tools(registry, settings.nutrition_database_path)
    register_health_calculator_tools(registry)
    register_math_tools(registry)
    logger.info("agent_tools_registered count=%d", len(registry.list()))
    app.state.database = database
    app.state.exercise_catalog = exercise_catalog
    app.state.food_catalog = food_catalog
    app.state.nutrition_store = nutrition_store
    app.state.memory = memory
    memory_ledger = MemoryLedger(database, memory)
    app.state.memory_ledger = memory_ledger
    app.state.local_supermemory = local_supermemory
    confirmations = ConfirmationEngine(database, exercise_catalog=exercise_catalog)
    app.state.agent = FitWhizAgent(
        database,
        OpenRouterLLMService(settings),
        registry,
        confirmations,
        timezone=settings.timezone_info(),
        memory=memory,
        memory_ledger=memory_ledger,
        memory_context_max_characters=settings.supermemory_context_max_characters,
    )
    app.state.telegram = TelegramService(settings, database, app.state.agent, confirmations, exercise_catalog)
    app.include_router(health_router)
    app.include_router(chat_router)
    app.include_router(exercises_router)
    app.include_router(foods_router)
    app.include_router(logs_router)
    app.include_router(memories_router)
    app.include_router(profile_router)
    app.include_router(templates_router)
    app.include_router(telegram_router)

    bundled_frontend = Path(__file__).parent / "frontend"
    development_frontend = Path(__file__).parents[3] / "fzfr" / "dist"
    frontend_dir = development_frontend if development_frontend.is_dir() else bundled_frontend
    app.mount("/assets", StaticFiles(directory=frontend_dir / "assets"), name="assets")
    if not settings.exercise_media_cdn_url and not settings.supabase_media_cdn():
        app.mount("/exercise-media", StaticFiles(directory=exercise_catalog.media_path, check_dir=False), name="exercise-media")

    @app.get("/", include_in_schema=False)
    def frontend() -> FileResponse:
        headers = {"Cache-Control": "no-cache, no-store, must-revalidate"} if settings.environment == "development" else None
        return FileResponse(frontend_dir / "index.html", headers=headers)

    return app


app = create_app()
