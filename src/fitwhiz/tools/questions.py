"""Tool that lets the agent request a focused clarification from the user."""

from pydantic import BaseModel, Field, field_validator

from fitwhiz.tools.registry import ToolAccess, ToolDefinition, ToolRegistry

ASK_USER_QUESTION_TOOL = "ask_user_question"


class AskUserQuestionInput(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=500,
        description="One concise question that supplies the missing information needed to continue.",
    )

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        question = value.strip()
        if not question:
            raise ValueError("question must contain non-whitespace text")
        return question


class AskUserQuestionOutput(BaseModel):
    question: str


def register_question_tools(registry: ToolRegistry) -> None:
    """Register interaction tools that return control to the chat user."""
    registry.register(
        ToolDefinition(
            name=ASK_USER_QUESTION_TOOL,
            description=(
                "Ask the user one concise clarifying question when essential information is missing "
                "or conflicting. Use only when available context and other tools cannot resolve it."
            ),
            input_model=AskUserQuestionInput,
            output_model=AskUserQuestionOutput,
            handler=lambda item: AskUserQuestionOutput(question=item.question),
            access=ToolAccess.READ,
        )
    )
