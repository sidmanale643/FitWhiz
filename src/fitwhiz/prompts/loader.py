"""Deterministic, package-safe prompt loading."""

from importlib.resources import files

PROMPT_VERSION = "v1"
AVAILABLE_SECTIONS = frozenset({"system", "style", "food_logging", "workout_logging", "nutrition_planning", "workout_planning"})


def load_prompt(section: str) -> str:
    if section not in AVAILABLE_SECTIONS:
        raise ValueError(f"Unknown prompt section: {section}")
    resource = files("fitwhiz.prompts").joinpath(PROMPT_VERSION, f"{section}.md")
    if not resource.is_file():
        raise RuntimeError(f"Required FitWhiz prompt is missing: {PROMPT_VERSION}/{section}.md")
    return resource.read_text(encoding="utf-8").strip()


def compose_prompt(*sections: str) -> str:
    """Join only explicitly requested sections in caller-supplied order."""
    return "\n\n".join(load_prompt(section) for section in sections)
