"""Structured JSON logging with redaction of unstructured messages."""

import json
import logging

from portfolio_assistant.application.request_context import request_id


class RedactedJSON(logging.Formatter):
    """Formatter that emits structured JSON and hides unstructured message text."""

    def format(self, record: logging.LogRecord) -> str:
        """Format a record as JSON with its request id and level."""
        fields: dict[str, object]
        try:
            fields = json.loads(record.getMessage())
        except ValueError, TypeError:
            # Non-structured messages cannot accidentally serialize exception text.
            fields = {"operation": "unstructured_event"}
        fields.setdefault("request_id", request_id.get())
        fields["level"] = record.levelname.lower()
        return json.dumps(fields)


def configure() -> None:
    """Attach the redacting JSON handler to the package logger once."""
    log = logging.getLogger("portfolio_assistant")
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(RedactedJSON())
        log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
