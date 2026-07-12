"""Internal coaching-memory tools exposed to the bounded agent loop."""

from fitwhiz.memory.models import RecordCoachingStrategyInput, RecordCoachingStrategyOutput
from fitwhiz.tools.registry import ToolAccess, ToolDefinition, ToolRegistry

RECORD_COACHING_STRATEGY_TOOL = "record_coaching_strategy"


def register_memory_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name=RECORD_COACHING_STRATEGY_TOOL,
            description=(
                "Record a measurable workout-adherence strategy only after the user explicitly agrees to try it. "
                "Use an evaluation window with timezone-aware ISO timestamps and the number of workout sessions the user agreed to complete. "
                "Do not use this for food preferences, ordinary advice, inferred commitments, or medical information."
            ),
            input_model=RecordCoachingStrategyInput,
            output_model=RecordCoachingStrategyOutput,
            handler=lambda _: (_ for _ in ()).throw(RuntimeError("This contextual tool must be executed by the agent.")),
            access=ToolAccess.MEMORY,
        )
    )
