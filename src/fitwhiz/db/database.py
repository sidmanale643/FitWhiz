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
    """
    ALTER TABLE meal_entries ADD COLUMN catalog_food_id TEXT;
    CREATE INDEX meal_entries_by_catalog ON meal_entries(user_id, catalog_food_id);
    """,
    """
    CREATE TABLE telegram_accounts (
        telegram_user_id TEXT PRIMARY KEY,
        fitwhiz_user_id TEXT NOT NULL UNIQUE REFERENCES users(id),
        authorized_at TEXT NOT NULL
    );
    CREATE TABLE telegram_chat_sessions (
        chat_id TEXT PRIMARY KEY,
        telegram_user_id TEXT NOT NULL REFERENCES telegram_accounts(telegram_user_id),
        fitwhiz_user_id TEXT NOT NULL REFERENCES users(id),
        session_id TEXT NOT NULL REFERENCES sessions(id),
        updated_at TEXT NOT NULL
    );
    CREATE TABLE telegram_profile_flows (
        telegram_user_id TEXT PRIMARY KEY REFERENCES telegram_accounts(telegram_user_id),
        chat_id TEXT NOT NULL,
        flow_id TEXT NOT NULL UNIQUE,
        step TEXT NOT NULL,
        draft_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE telegram_update_receipts (
        update_id INTEGER PRIMARY KEY,
        status TEXT NOT NULL CHECK(status IN ('processing','completed','failed')),
        received_at TEXT NOT NULL,
        completed_at TEXT
    );
    CREATE TABLE telegram_interactions (
        interaction_key TEXT PRIMARY KEY,
        telegram_user_id TEXT NOT NULL REFERENCES telegram_accounts(telegram_user_id),
        chat_id TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        consumed_at TEXT
    );
    """,
    """
    CREATE TABLE memory_outbox (
        id TEXT PRIMARY KEY,
        operation TEXT NOT NULL CHECK(operation IN ('add','delete')),
        user_id TEXT NOT NULL,
        session_id TEXT,
        container_tag TEXT NOT NULL,
        custom_id TEXT NOT NULL,
        idempotency_key TEXT,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','processing','completed','failed')) DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        next_attempt_at TEXT NOT NULL,
        last_error TEXT,
        created_at TEXT NOT NULL,
        completed_at TEXT
    );
    CREATE UNIQUE INDEX memory_outbox_idempotency
        ON memory_outbox(operation,custom_id,idempotency_key)
        WHERE idempotency_key IS NOT NULL;
    CREATE INDEX memory_outbox_pending
        ON memory_outbox(status,next_attempt_at,created_at);

    CREATE TABLE coaching_strategies (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        session_id TEXT NOT NULL,
        situation TEXT NOT NULL,
        strategy TEXT NOT NULL,
        expected_sessions INTEGER NOT NULL,
        evaluation_start TEXT NOT NULL,
        evaluation_end TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','supported','partial','inconclusive')) DEFAULT 'pending',
        outcome_json TEXT,
        created_at TEXT NOT NULL,
        evaluated_at TEXT
    );
    CREATE INDEX coaching_strategies_due
        ON coaching_strategies(user_id,status,evaluation_end);
    """,
    """
    CREATE TABLE memory_claims (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        category TEXT NOT NULL CHECK(category IN ('goals','food_preferences','workout_preferences','constraints','recurring_difficulties','successful_strategies','current_experiments','uncertain')),
        statement TEXT,
        normalized_hash TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('active','retired','forgotten')) DEFAULT 'active',
        rationale TEXT NOT NULL,
        confidence TEXT NOT NULL CHECK(confidence IN ('high','medium','low')),
        confidence_reason TEXT NOT NULL,
        structured_key TEXT,
        version INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        retired_at TEXT,
        forgotten_at TEXT
    );
    CREATE UNIQUE INDEX memory_claim_structured_key ON memory_claims(user_id,structured_key) WHERE structured_key IS NOT NULL;
    CREATE INDEX memory_claims_for_user ON memory_claims(user_id,status,category,updated_at DESC);
    CREATE INDEX memory_claim_dedupe ON memory_claims(user_id,normalized_hash,status);

    CREATE TABLE memory_claim_sources (
        id TEXT PRIMARY KEY,
        claim_id TEXT NOT NULL REFERENCES memory_claims(id) ON DELETE CASCADE,
        source_type TEXT NOT NULL,
        source_id TEXT NOT NULL,
        session_id TEXT,
        message_id TEXT,
        channel TEXT,
        excerpt TEXT,
        source_at TEXT NOT NULL,
        UNIQUE(claim_id,source_type,source_id)
    );
    CREATE INDEX memory_sources_for_session ON memory_claim_sources(session_id,claim_id);

    CREATE TABLE memory_extraction_jobs (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        session_id TEXT NOT NULL,
        message_id TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','processing','completed','failed')) DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT,
        created_at TEXT NOT NULL,
        completed_at TEXT,
        UNIQUE(user_id,message_id)
    );

    CREATE TABLE memory_forget_tombstones (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        source_type TEXT NOT NULL,
        source_id_hash TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(user_id,source_type,source_id_hash,content_hash)
    );
    """,
    """
    CREATE TABLE memory_index_state (
        user_id TEXT PRIMARY KEY,
        status TEXT NOT NULL CHECK(status IN ('ready')),
        updated_at TEXT NOT NULL
    );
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
