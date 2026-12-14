"""Request-scoped model role and experiment variant."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token

_role: ContextVar[str] = ContextVar("llm_role", default="default")
_variant: ContextVar[str] = ContextVar("experiment_variant", default="control")


def bind_llm_role(role: str) -> Token:
    return _role.set(role)


def reset_llm_role(token: Token) -> None:
    _role.reset(token)


@contextmanager
def llm_role(role: str):
    token = bind_llm_role(role)
    try:
        yield
    finally:
        reset_llm_role(token)


def current_llm_role() -> str:
    return _role.get()


def bind_variant(variant: str) -> Token:
    return _variant.set(variant)


def reset_variant(token: Token) -> None:
    _variant.reset(token)


def current_variant() -> str:
    return _variant.get()
