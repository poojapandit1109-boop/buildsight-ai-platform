import json
import logging

import pytest

from buildsight.core.config import Settings
from buildsight.core.logging import (
    DevelopmentFormatter,
    JsonFormatter,
    configure_logging,
    get_logger,
)


@pytest.fixture(autouse=True)
def restore_root_logger():
    """Restore global logging state after each test."""

    root_logger = logging.getLogger()
    original_handlers = root_logger.handlers[:]
    original_level = root_logger.level

    yield

    for handler in root_logger.handlers[:]:
        if handler not in original_handlers:
            handler.close()

    root_logger.handlers[:] = original_handlers
    root_logger.setLevel(original_level)


def test_development_formatter_includes_log_fields():
    formatter = DevelopmentFormatter()

    record = logging.LogRecord(
        name="buildsight.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Development message",
        args=(),
        exc_info=None,
    )

    output = formatter.format(record)

    assert "INFO" in output
    assert "buildsight.test" in output
    assert "Development message" in output


def test_json_formatter_produces_structured_output():
    formatter = JsonFormatter()

    record = logging.LogRecord(
        name="buildsight.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=20,
        msg="Structured message",
        args=(),
        exc_info=None,
    )

    output = formatter.format(record)
    payload = json.loads(output)

    assert payload["level"] == "WARNING"
    assert payload["logger"] == "buildsight.test"
    assert payload["message"] == "Structured message"
    assert "timestamp" in payload


def test_json_formatter_includes_exception_information():
    formatter = JsonFormatter()

    try:
        raise ValueError("Expected test exception")
    except ValueError:
        record = logging.LogRecord(
            name="buildsight.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=30,
            msg="Operation failed",
            args=(),
            exc_info=__import__("sys").exc_info(),
        )

    payload = json.loads(formatter.format(record))

    assert payload["message"] == "Operation failed"
    assert "ValueError" in payload["exception"]
    assert "Expected test exception" in payload["exception"]


def test_development_environment_uses_readable_output(capsys):
    settings = Settings(
        _env_file=None,
        app_env="development",
        debug=True,
    )

    configure_logging(settings)

    logger = get_logger("buildsight.development_test")
    logger.info("Development logging works")

    output = capsys.readouterr().out

    assert "INFO" in output
    assert "buildsight.development_test" in output
    assert "Development logging works" in output
    assert not output.strip().startswith("{")


def test_production_environment_uses_json_output(capsys):
    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
    )

    configure_logging(settings)

    logger = get_logger("buildsight.production_test")
    logger.info("Production logging works")

    output = capsys.readouterr().out
    payload = json.loads(output.strip())

    assert payload["level"] == "INFO"
    assert payload["logger"] == "buildsight.production_test"
    assert payload["message"] == "Production logging works"


def test_production_configuration_filters_debug_messages(capsys):
    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
    )

    configure_logging(settings)

    logger = get_logger("buildsight.level_test")
    logger.debug("This message should be filtered")
    logger.info("This message should appear")

    output = capsys.readouterr().out

    assert "This message should appear" in output
    assert "This message should be filtered" not in output


def test_repeated_configuration_does_not_duplicate_handlers():
    settings = Settings(_env_file=None)

    configure_logging(settings)
    configure_logging(settings)

    root_logger = logging.getLogger()

    assert len(root_logger.handlers) == 1


def test_get_logger_rejects_empty_name():
    with pytest.raises(ValueError, match="Logger name must not be empty"):
        get_logger("   ")


def test_get_logger_returns_named_logger():
    logger = get_logger("buildsight.unit_test")

    assert isinstance(logger, logging.Logger)
    assert logger.name == "buildsight.unit_test"
