"""Who the current request or background job is acting for."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

current_user: ContextVar[int | None] = ContextVar("current_user", default=None)
current_is_admin: ContextVar[bool] = ContextVar("current_is_admin", default=False)


@contextmanager
def acting_as(user_id: int, is_admin: bool = False):
    t1, t2 = current_user.set(user_id), current_is_admin.set(is_admin)
    try:
        yield
    finally:
        current_user.reset(t1)
        current_is_admin.reset(t2)
