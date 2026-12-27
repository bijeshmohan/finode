"""The log's two forms: a JSON object per line in production (`FINODE_LOG_FORMAT=json`), plain text while developing.

An error's own message can repeat what a person typed (a payee, an amount, an account's name), and so can the
database's. The JSON log leaves those messages out: it has the error's type, the lines of code it went through and, for
a database error, the code and the constraint. The text log, on the developer's own machine, has everything. Names are
OpenTelemetry's, where it has one."""

import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from sqlalchemy.exc import DBAPIError

# What every LogRecord has; anything else on one came in through `extra`.
_STANDARD = {*vars(logging.LogRecord("", 0, "", 0, "", None, None)), "message", "asctime", "taskName", "color_message"}
_DEEPEST = 10


def extras(record: logging.LogRecord) -> dict[str, Any]:
    return {k: v for k, v in vars(record).items() if k not in _STANDARD}


def database_facts(error: BaseException) -> dict[str, str]:
    """The code and the constraint of a database error, which say what went wrong without the values it was about."""
    if not isinstance(error, DBAPIError):
        return {}
    diagnosis = getattr(error.orig, "diag", None)
    facts = {
        "db.response.status_code": getattr(error.orig, "sqlstate", None),
        "db.constraint": getattr(diagnosis, "constraint_name", None),
        "db.collection.name": getattr(diagnosis, "table_name", None),
    }
    return {k: str(v) for k, v in facts.items() if v}


def error_name(error: BaseException) -> str:
    kind = type(error)
    return kind.__qualname__ if kind.__module__ == "builtins" else f"{kind.__module__}.{kind.__qualname__}"


def stack_of(error: BaseException, depth: int = 0) -> str:
    """The error as Python prints it, causes and groups included, without any of the messages."""
    parts = []
    before = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
    if before is not None and depth < _DEEPEST:
        parts += [stack_of(before, depth + 1), "\nThen:\n"]
    parts += traceback.format_tb(error.__traceback__)
    facts = " ".join(f"{k}={v}" for k, v in database_facts(error).items())
    parts.append(f"{error_name(error)} {facts}".rstrip())
    if isinstance(error, BaseExceptionGroup) and depth < _DEEPEST:
        parts += [f"\nIn the group:\n{stack_of(e, depth + 1)}" for e in error.exceptions]
    return "".join(parts)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if (span := trace.get_current_span().get_span_context()).is_valid:
            line |= {"trace_id": trace.format_trace_id(span.trace_id), "span_id": trace.format_span_id(span.span_id)}
        line |= extras(record)
        error = record.exc_info[1] if record.exc_info else None
        if error is not None:
            line |= {"error.type": error_name(error), **database_facts(error), "exception.stacktrace": stack_of(error)}
        return json.dumps(line, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")

    def formatMessage(self, record: logging.LogRecord) -> str:
        said = " ".join(f"{k}={v}" for k, v in extras(record).items())
        return f"{super().formatMessage(record)} {said}".rstrip()


class AlreadyLogged(logging.Filter):
    """Drops the server's own report of an error the request's log line has told already (`requests.py`)."""

    def filter(self, record: logging.LogRecord) -> bool:
        error = record.exc_info[1] if record.exc_info else None
        return not getattr(error, "finode_logged", False)


def configure(log_format: str, level: str) -> None:
    """Everything the process logs, the server's and the libraries' lines included, goes out in one form."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if log_format == "json" else TextFormatter())
    handler.addFilter(AlreadyLogged())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error"):
        server = logging.getLogger(name)
        server.handlers, server.propagate = [], True
    # finode writes its own line per request. The server's would carry the whole address, with what was searched for.
    access = logging.getLogger("uvicorn.access")
    access.handlers, access.propagate = [], False
    # These name every address they call and every message they get.
    for name in ("httpx", "httpx2", "httpcore", "mcp"):
        logging.getLogger(name).setLevel(logging.WARNING)
