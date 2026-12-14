"""Human-in-the-loop outline approval node."""

from __future__ import annotations

from langgraph.types import interrupt

from ..domain.jobs import JobCancelled
from ..ports.events import emit_event
from ..schemas.models import Plan, State
from ..schemas.node_io import OutlineInput, OutlineOutput


class OutlineApproval:
    async def __call__(self, state: State) -> dict:
        data = OutlineInput.model_validate(state)
        plan = data.plan
        await emit_event(
            "outline_ready",
            {"plan": plan.model_dump()},
        )
        decision = interrupt(
            {
                "stage": "outline_approval",
                "plan": plan.model_dump(),
            }
        )
        if isinstance(decision, dict):
            approved = bool(decision.get("approved", False))
            revised = decision.get("plan")
        else:
            approved = bool(decision)
            revised = None
        if not approved:
            raise JobCancelled("Outline was rejected by the reviewer.")
        if revised:
            output = OutlineOutput(plan=Plan(**revised))
            return {"plan": output.plan}
        return {}
