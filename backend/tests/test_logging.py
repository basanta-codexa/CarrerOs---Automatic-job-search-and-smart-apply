import json
import logging

from app.logging_config import JsonFormatter


def test_formatter_emits_parseable_json() -> None:
    record = logging.LogRecord(
        name="careeros.health",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="startup complete env=%s",
        args=("development",),
        exc_info=None,
    )

    payload = json.loads(JsonFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "careeros.health"
    assert payload["message"] == "startup complete env=development"
    assert payload["timestamp"].endswith("+00:00")
