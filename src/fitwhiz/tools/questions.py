"""Tool that lets the agent request a focused clarification from the user."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from fitwhiz.tools.registry import ToolAccess, ToolDefinition, ToolRegistry

ASK_USER_QUESTION_TOOL = "ask_user_question"
QuestionType = Literal["direct", "multiple_choice"]
QuestionOption = Annotated[str, Field(min_length=1, max_length=120)]


class _AskUserQuestionPayload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "allOf": [
                {
                    "if": {"properties": {"question_type": {"const": "direct"}}},
                    "then": {"properties": {"options": {"maxItems": 0}}},
                },
                {
                    "if": {"properties": {"question_type": {"const": "multiple_choice"}}},
                    "then": {"properties": {"options": {"minItems": 2, "maxItems": 3}}},
                },
            ]
        },
    )

    question: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "One concise question for the user. Ask for only the missing information that is needed "
            "to continue, and do not combine unrelated questions."
        ),
    )
    question_type: QuestionType = Field(
        description=(
            "How the user should answer. Use direct when the user should provide free-form text. "
            "Use multiple_choice only when two or three concise options cover the likely answers."
        )
    )
    options: list[QuestionOption] = Field(
        min_length=0,
        max_length=3,
        description=(
            "Answer labels shown as quick choices. For direct questions, this must be an empty array. "
            "For multiple_choice questions, provide exactly two or three distinct concise options."
        ),
    )

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        question = value.strip()
        if not question:
            raise ValueError("question must contain non-whitespace text")
        return question

    @field_validator("options")
    @classmethod
    def normalize_options(cls, values: list[str]) -> list[str]:
        options = [value.strip() for value in values]
        if any(not value for value in options):
            raise ValueError("options must contain non-whitespace labels")
        normalized = [value.casefold() for value in options]
        if len(normalized) != len(set(normalized)):
            raise ValueError("options must be distinct")
        return options

    @model_validator(mode="after")
    def validate_question_type(self) -> "_AskUserQuestionPayload":
        option_count = len(self.options)
        if self.question_type == "direct" and option_count:
            raise ValueError("direct questions must not include options")
        if self.question_type == "multiple_choice" and option_count not in {2, 3}:
            raise ValueError("multiple_choice questions must include two or three options")
        return self


class AskUserQuestionInput(_AskUserQuestionPayload):
    """Validated arguments supplied by the model to the ask-user-question tool."""


class AskUserQuestionOutput(_AskUserQuestionPayload):
    """Structured question data returned to the chat API and frontend."""


def register_question_tools(registry: ToolRegistry) -> None:
    """Register interaction tools that return control to the chat user."""
    registry.register(
        ToolDefinition(
            name=ASK_USER_QUESTION_TOOL,
            description=(
                "Ask the user exactly one focused clarification when essential information is missing or "
                "conflicting and available context or tools cannot resolve it. Choose direct for a free-form "
                "answer. Choose multiple_choice only when two or three concise options cover the likely "
                "answers; the user may still type a custom answer. Never use this tool for information that "
                "can be answered from the conversation or available tools."
            ),
            input_model=AskUserQuestionInput,
            output_model=AskUserQuestionOutput,
            handler=lambda item: AskUserQuestionOutput(
                question=item.question,
                question_type=item.question_type,
                options=item.options,
            ),
            access=ToolAccess.READ,
        )
    )
