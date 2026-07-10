"""Small, explicit SQLite database layer with numbered migrations."""

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)


MIGRATIONS = [
    """
    CREATE TABLE users (id TEXT PRIMARY KEY, display_name TEXT, profile_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
    CREATE TABLE sessions (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE TABLE messages (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), session_id TEXT NOT NULL REFERENCES sessions(id), role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE tool_traces (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), session_id TEXT NOT NULL REFERENCES sessions(id), tool_name TEXT NOT NULL, arguments_json TEXT NOT NULL, result_json TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE pending_actions (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), session_id TEXT NOT NULL REFERENCES sessions(id), payload_json TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','confirmed','cancelled')), created_at TEXT NOT NULL, resolved_at TEXT);
    CREATE UNIQUE INDEX one_pending_action_per_session ON pending_actions(session_id) WHERE status = 'pending';
    CREATE TABLE foods (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), name TEXT NOT NULL, nutrition_json TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE food_portions (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), food_id TEXT NOT NULL REFERENCES foods(id), quantity REAL NOT NULL, unit TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE meal_entries (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), session_id TEXT REFERENCES sessions(id), food_id TEXT REFERENCES foods(id), meal_type TEXT, quantity REAL NOT NULL, unit TEXT NOT NULL, nutrition_snapshot_json TEXT NOT NULL, eaten_at TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE exercises (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), name TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, UNIQUE(user_id, name));
    CREATE TABLE workouts (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), session_id TEXT REFERENCES sessions(id), name TEXT NOT NULL, started_at TEXT, completed_at TEXT, notes TEXT, created_at TEXT NOT NULL);
    CREATE TABLE workout_exercises (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), workout_id TEXT NOT NULL REFERENCES workouts(id), exercise_id TEXT REFERENCES exercises(id), exercise_name TEXT NOT NULL, sets INTEGER NOT NULL, reps INTEGER, weight_kg REAL, duration_seconds INTEGER);
    CREATE TABLE measurements (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), measured_on TEXT NOT NULL, values_json TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE targets (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), values_json TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
    CREATE UNIQUE INDEX one_active_target_per_user ON targets(user_id) WHERE active = 1;
    CREATE TABLE plans (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL, title TEXT NOT NULL, content_json TEXT NOT NULL, created_at TEXT NOT NULL);
    """,
    """
    ALTER TABLE pending_actions ADD COLUMN client_message_id TEXT;
    ALTER TABLE pending_actions ADD COLUMN result_json TEXT;
    CREATE UNIQUE INDEX pending_action_client_message ON pending_actions(session_id, client_message_id) WHERE client_message_id IS NOT NULL;
    """,
    """
    ALTER TABLE meal_entries ADD COLUMN food_name TEXT;
    """,
    """
    CREATE TABLE templates (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id),
        kind TEXT NOT NULL CHECK(kind IN ('workout', 'meal_plan')),
        name TEXT NOT NULL,
        content_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX templates_for_user ON templates(user_id, kind, updated_at DESC);
    """,
    """
    ALTER TABLE workout_exercises ADD COLUMN catalog_exercise_id TEXT;
    CREATE INDEX workout_exercises_by_catalog ON workout_exercises(user_id, catalog_exercise_id);
    """,
]


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._memory_connection: sqlite3.Connection | None = None

    def connect(self) -> sqlite3.Connection:
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        if self.path == ":memory:" and self._memory_connection is not None:
            return self._memory_connection
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        if self.path == ":memory:":
            self._memory_connection = connection
        return connection

    def migrate(self) -> None:
        with self.transaction() as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY)")
            applied = {row["version"] for row in connection.execute("SELECT version FROM schema_migrations")}
            for version, migration in enumerate(MIGRATIONS, start=1):
                if version not in applied:
                    logger.info("database_migration_started version=%d", version)
                    connection.executescript(migration)
                    connection.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
                    logger.info("database_migration_completed version=%d", version)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            logger.exception("database_transaction_rolled_back database=%s", self.path)
            raise
        finally:
            if connection is not self._memory_connection:
                connection.close()
