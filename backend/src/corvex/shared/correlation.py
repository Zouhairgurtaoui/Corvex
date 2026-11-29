"""Operation identifiers carried in context rather than global mutable request state."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import uuid4

_correlation_id: ContextVar[str | None] = ContextVar("corvex_correlation_id", default=None)


def get_correlation_id() -> str | None:
    return _correlation_id.get()


@contextmanager
def correlation_scope() -> Iterator[str]:
    """Start an operation and restore the enclosing context when it finishes."""
    identifier = uuid4().hex
    token = _correlation_id.set(identifier)
    try:
        yield identifier
    finally:
        _correlation_id.reset(token)
