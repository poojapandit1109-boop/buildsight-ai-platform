import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from buildsight.core.config import Settings, get_settings


class JsonFormatter(logging.Formatter):
    """Format log records as structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(
            record.created,
            tz=UTC,
        ).isoformat()

        payload: dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False)


class DevelopmentFormatter(logging.Formatter):
    """Format readable logs for local development."""

    def __init__(self) -> None:
        super().__init__(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )


def configure_logging(settings: Settings | None = None) -> None:
    """Configure the application root logger."""

    resolved_settings = settings or get_settings()

    log_level = logging.DEBUG if resolved_settings.debug else logging.INFO

    handler = logging.StreamHandler(sys.stdout)

    if resolved_settings.app_env == "production":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(DevelopmentFormatter())

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Replace existing handlers to prevent duplicate log records.
    root_logger.handlers.clear()
    root_logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a named application logger."""

    if not name.strip():
        raise ValueError("Logger name must not be empty.")

    return logging.getLogger(name)
