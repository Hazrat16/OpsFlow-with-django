"""The current request's id, readable anywhere (logs, Celery tasks).

A ContextVar is like Node's AsyncLocalStorage: each request (thread or
asyncio task) sees its own value, without passing it through every call.
"""

import re
import uuid
from contextvars import ContextVar

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

# Accept an id from the proxy (nginx sets one, so its access log and ours
# match) only if it looks like an id: no header injection, no huge values.
VALID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def get_request_id() -> str | None:
    return _request_id.get()


def set_request_id(value: str | None):
    return _request_id.set(value)


def reset_request_id(token) -> None:
    _request_id.reset(token)


def new_request_id(incoming: str | None = None) -> str:
    return incoming if incoming and VALID.match(incoming) else uuid.uuid4().hex
