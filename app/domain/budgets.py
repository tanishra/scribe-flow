"""Token and cost budget enforcement for a generation job."""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass, field


class BudgetExceeded(RuntimeError):
    """Raised when a job exceeds its token or cost budget."""


@dataclass
class BudgetUsage:
    tokens: int = 0
    cost_usd: float = 0.0
    per_node: dict[str, int] = field(default_factory=dict)


_state: ContextVar[BudgetUsage | None] = ContextVar("job_budget", default=None)
_limits: ContextVar[tuple[int, float, int] | None] = ContextVar(
    "job_budget_limits",
    default=None,
)


def bind_budget(
    *,
    token_limit: int,
    cost_limit_usd: float,
    node_token_limit: int,
) -> tuple[Token, Token]:
    return (
        _state.set(BudgetUsage()),
        _limits.set((token_limit, cost_limit_usd, node_token_limit)),
    )


def reset_budget(tokens: tuple[Token, Token]) -> None:
    _state.reset(tokens[0])
    _limits.reset(tokens[1])


def charge(tokens: int, cost_usd: float = 0.0, *, node: str = "llm") -> None:
    usage = _state.get()
    limits = _limits.get()
    if usage is None or limits is None:
        return
    if tokens < 0 or cost_usd < 0:
        raise ValueError("Budget charges cannot be negative.")

    usage.tokens += tokens
    usage.cost_usd += cost_usd
    usage.per_node[node] = usage.per_node.get(node, 0) + tokens

    token_limit, cost_limit, node_limit = limits
    if usage.per_node[node] > node_limit:
        raise BudgetExceeded(
            f"Node '{node}' exceeded its {node_limit} token budget."
        )
    if usage.tokens > token_limit:
        raise BudgetExceeded(
            f"Job exceeded its {token_limit} token budget."
        )
    if usage.cost_usd > cost_limit:
        raise BudgetExceeded(
            f"Job exceeded its ${cost_limit:.2f} cost budget."
        )


def usage_snapshot() -> BudgetUsage | None:
    usage = _state.get()
    if usage is None:
        return None
    return BudgetUsage(
        tokens=usage.tokens,
        cost_usd=usage.cost_usd,
        per_node=dict(usage.per_node),
    )
