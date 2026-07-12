"""Workout adherence experiments backed by verified FitWhiz logs."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.memory.models import RecordCoachingStrategyInput, RecordCoachingStrategyOutput
from fitwhiz.memory.service import MemoryService


class PersonalPlaybook:
    def __init__(self, database: Database, memory: MemoryService) -> None:
        self.database = database
        self.memory = memory

    def record(
        self,
        user_id: UUID,
        session_id: UUID,
        draft: RecordCoachingStrategyInput,
    ) -> RecordCoachingStrategyOutput:
        if draft.evaluation_end <= draft.evaluation_start:
            raise ValueError("evaluation_end must be after evaluation_start")
        now = self._now()
        with self.database.transaction() as conn:
            existing = conn.execute(
                "SELECT id,status FROM coaching_strategies WHERE user_id=? AND session_id=? AND strategy=? "
                "AND evaluation_start=? AND evaluation_end=? ORDER BY created_at DESC LIMIT 1",
                (
                    str(user_id),
                    str(session_id),
                    draft.strategy,
                    draft.evaluation_start.astimezone(UTC).isoformat(),
                    draft.evaluation_end.astimezone(UTC).isoformat(),
                ),
            ).fetchone()
            if existing:
                return RecordCoachingStrategyOutput(strategy_id=existing["id"], status=existing["status"])
            strategy_id = uuid4()
            conn.execute(
                "INSERT INTO coaching_strategies("
                "id,user_id,session_id,situation,strategy,expected_sessions,evaluation_start,evaluation_end,status,created_at"
                ") VALUES (?,?,?,?,?,?,?,?,'pending',?)",
                (
                    str(strategy_id),
                    str(user_id),
                    str(session_id),
                    draft.situation,
                    draft.strategy,
                    draft.expected_sessions,
                    draft.evaluation_start.astimezone(UTC).isoformat(),
                    draft.evaluation_end.astimezone(UTC).isoformat(),
                    now,
                ),
            )
        self.memory.enqueue_document(
            user_id=user_id,
            session_id=session_id,
            custom_id=f"fitwhiz-strategy:{strategy_id}",
            content=(
                f"Situation: {draft.situation}\nStrategy the user explicitly agreed to try: {draft.strategy}\n"
                f"Expected completed workout sessions: {draft.expected_sessions}\n"
                f"Evaluation window: {draft.evaluation_start.isoformat()} to {draft.evaluation_end.isoformat()}."
            ),
            metadata={
                "source": "fitwhiz",
                "memoryType": "strategy",
                "domain": "workout",
                "strategyId": str(strategy_id),
                "status": "pending",
            },
        )
        return RecordCoachingStrategyOutput(strategy_id=str(strategy_id), status="pending")

    def evaluate_due(self, user_id: UUID) -> list[dict[str, object]]:
        now = self._now()
        with self.database.transaction() as conn:
            strategies = conn.execute(
                "SELECT * FROM coaching_strategies WHERE user_id=? AND status='pending' AND evaluation_end<=? "
                "ORDER BY evaluation_end",
                (str(user_id), now),
            ).fetchall()

        outcomes: list[dict[str, object]] = []
        for strategy in strategies:
            with self.database.transaction() as conn:
                completed = conn.execute(
                    "SELECT COUNT(*) AS count FROM workouts WHERE user_id=? AND completed_at IS NOT NULL "
                    "AND completed_at>=? AND completed_at<=?",
                    (str(user_id), strategy["evaluation_start"], strategy["evaluation_end"]),
                ).fetchone()["count"]
                expected = int(strategy["expected_sessions"])
                status = "supported" if completed >= expected else "partial" if completed > 0 else "inconclusive"
                outcome = {
                    "expected_sessions": expected,
                    "completed_sessions": completed,
                    "status": status,
                    "evidence_source": "fitwhiz_workout_logs",
                }
                conn.execute(
                    "UPDATE coaching_strategies SET status=?,outcome_json=?,evaluated_at=? WHERE id=? AND status='pending'",
                    (status, json.dumps(outcome), now, strategy["id"]),
                )
            self.memory.enqueue_document(
                user_id=user_id,
                session_id=UUID(strategy["session_id"]),
                custom_id=f"fitwhiz-outcome:{strategy['id']}",
                content=(
                    f"Workout strategy: {strategy['strategy']}\nSituation: {strategy['situation']}\n"
                    f"Recorded result: {completed} of {expected} expected sessions were completed.\n"
                    f"Assessment: {status}."
                    + (" A zero count is inconclusive because the user may not have logged workouts." if completed == 0 else "")
                ),
                metadata={
                    "source": "fitwhiz",
                    "memoryType": "outcome",
                    "domain": "workout",
                    "strategyId": strategy["id"],
                    "status": status,
                },
            )
            outcomes.append(
                {
                    "strategy_id": strategy["id"],
                    "situation": strategy["situation"],
                    "strategy": strategy["strategy"],
                    **outcome,
                }
            )
        return outcomes

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()
