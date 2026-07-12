"""Typed contracts for memory retrieval and coaching experiments."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class MemoryType(StrEnum):
    GENERAL = "general"
    PREFERENCE = "preference"
    STRATEGY = "strategy"
    OUTCOME = "outcome"


class MemoryContext(BaseModel):
    static_facts: list[str] = Field(default_factory=list)
    dynamic_context: list[str] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)
    relevant_memories: list[str] = Field(default_factory=list)

    def is_empty(self) -> bool:
        return not any((self.static_facts, self.dynamic_context, self.preferences, self.relevant_memories))


class RecalledMemory(BaseModel):
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class RecordCoachingStrategyInput(BaseModel):
    situation: str = Field(min_length=1, max_length=500)
    strategy: str = Field(min_length=1, max_length=500)
    expected_sessions: int = Field(ge=1, le=14)
    evaluation_start: datetime
    evaluation_end: datetime

    @model_validator(mode="after")
    def validate_window(self) -> "RecordCoachingStrategyInput":
        if self.evaluation_start.tzinfo is None or self.evaluation_end.tzinfo is None:
            raise ValueError("evaluation timestamps must include a timezone")
        if self.evaluation_end <= self.evaluation_start:
            raise ValueError("evaluation_end must be after evaluation_start")
        return self


class RecordCoachingStrategyOutput(BaseModel):
    strategy_id: str
    status: str
