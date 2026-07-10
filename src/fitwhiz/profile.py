"""Local, optional profile context for FitWhiz conversations."""

from pathlib import Path


MAX_PROFILE_CHARACTERS = 8_000


def load_profile_context(path: str | Path) -> str:
    """Read a local profile file when one exists, without failing requests if it does not."""
    profile_path = Path(path)
    if not profile_path.is_file():
        return ""
    return profile_path.read_text(encoding="utf-8")[:MAX_PROFILE_CHARACTERS].strip()
