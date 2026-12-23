"""Logs as one JSON object per line, for a log pipeline (CloudWatch,
Loki, Datadog) to index and search: level, logger, message, request_id and
any `extra={...}` fields become queryable."""

import json
import logging
from datetime import UTC, datetime

from .request_id import get_request_id

# Attributes every LogRecord has; anything else came from extra={...}.
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "request_id"}


class RequestIDFilter(logging.Filter):
    """Adds record.request_id (None outside a request or task)."""

    def filter(self, record):
        record.request_id = get_request_id()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None),
        }
        entry |= {k: v for k, v in vars(record).items() if k not in _STANDARD}
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)
