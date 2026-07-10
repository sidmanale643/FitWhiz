"""Write-draft tools exposed to the FitWhiz agent."""

from fitwhiz.models.domain import FoodDraft
from fitwhiz.tools.registry import ToolAccess, ToolDefinition, ToolRegistry


DRAFT_FOOD_LOG_TOOL = "draft_food_log"


def register_action_tools(registry: ToolRegistry) -> None:
    """Register validated drafts; the agent owns confirmation and persistence."""
    registry.register(
        ToolDefinition(
            name=DRAFT_FOOD_LOG_TOOL,
            description=(
                "Prepare a food or meal entry for confirmation. Use this when the user asks to log food and the food name, "
                "amount, unit, meal type, and estimated nutrition are known. This does not save immediately; FitWhiz will "
                "show the proposed entry and ask the user to confirm it."
            ),
            input_model=FoodDraft,
            output_model=FoodDraft,
            handler=lambda draft: draft,
            access=ToolAccess.WRITE,
        )
    )
