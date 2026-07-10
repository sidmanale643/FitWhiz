"""Application logging configuration."""

import logging


LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: str) -> None:
    """Configure concise process-wide logs for the application entrypoint."""
    resolved_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=resolved_level,
        format=LOG_FORMAT,
    )
    # Uvicorn may install handlers before the application factory runs.
    logging.getLogger().setLevel(resolved_level)
