"""Decision validation stage.

Every proposal produced by an agent node must pass this gate before the
authoritative simulation engine is allowed to touch colony state. The engine
still re-checks the same rules (defense in depth); this stage exists so the
graph can reject, retry, or sanitize a bad proposal without ever applying it.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from ..models import AgentAction, AgentDecision
from ..simulation.engine import VALID_ACTION_TARGETS

PRIORITIES = ("low", "medium", "high", "critical")


def validate_decision(
    agent_id: str,
    decision: AgentDecision | None,
    *,
    allowed_actions: Iterable[str] | None = None,
) -> list[str]:
    """Return a list of human-readable problems. Empty means valid."""
    if decision is None:
        return ["the agent returned no decision"]

    if not isinstance(decision, AgentDecision):
        try:
            decision = AgentDecision.model_validate(decision)
        except Exception as exc:  # pragma: no cover - defensive schema guard
            return [f"decision does not match the schema: {exc}"]

    errors: list[str] = []
    if not decision.message.strip():
        errors.append("message is empty")
    if decision.priority not in PRIORITIES:
        errors.append(f"priority {decision.priority!r} is not recognized")

    action = decision.action
    if action.type == "none":
        return errors

    permitted = set(allowed_actions or ())
    if permitted and action.type not in permitted:
        errors.append(f"action {action.type!r} is not authorized for {agent_id}")

    targets = VALID_ACTION_TARGETS.get(action.type)
    if targets is None:
        errors.append(f"action {action.type!r} is not a known engine action")
    elif action.target not in targets:
        errors.append(f"target {action.target!r} is unsafe for {action.type!r}")

    if action.intensity < 1:
        errors.append("action intensity is below the engine threshold")
    if action.intensity > 100:
        errors.append("action intensity exceeds 100")
    return errors


def sanitized_decision(decision: AgentDecision | None, reason: str) -> AgentDecision:
    """Build a safe replacement decision that cannot change colony state.

    The message/reasoning are preserved for the UI and audit log, but the
    physical action is replaced with ``none`` so an invalid proposal can never
    reach ``ColonySimulation.apply_action``.
    """
    safe_reason = reason[:300]
    if decision is None:
        return AgentDecision(
            message="No valid decision was produced; no physical action taken.",
            reasoning=safe_reason,
            priority="medium",
            action=AgentAction(type="none", target="none", intensity=0, reason=safe_reason),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    return decision.model_copy(
        update={
            "action": AgentAction(
                type="none",
                target="none",
                intensity=0,
                reason=safe_reason,
            )
        }
    )
