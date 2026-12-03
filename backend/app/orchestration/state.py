"""Typed shared state for the AETHER LangGraph orchestration.

The state is deliberately made of plain, serializable values plus the existing
Pydantic decision model. LangGraph merges parallel branch writes with the
reducers declared here; there is no persistent checkpoint backend.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from ..models import AgentDecision


# Canonical crew order. It fixes the commit order so parallel inference still
# produces a deterministic sequence of state changes.
AGENT_ORDER: tuple[str, ...] = ("aria", "marcus", "elena", "david", "nova")


class AgentCandidate(TypedDict, total=False):
    """One raw proposal produced by an agent node (one LLM attempt)."""

    agent_id: str
    attempt: int
    directive: str
    decision: AgentDecision | None
    error: str | None
    error_type: str | None


class FinalDecision(TypedDict, total=False):
    """Terminal outcome for one participant after validation."""

    agent_id: str
    ok: bool
    applied: bool
    decision: AgentDecision | None
    errors: list[str]
    note: str | None
    attempts: int
    error: str | None
    error_type: str | None


class OrchestrationState(TypedDict, total=False):
    """Shared graph state.

    ``candidates`` is append-only because agent nodes run in parallel. The
    validation node is the only writer of ``attempts`` and ``finalized``, so a
    retry replaces the previous attempt instead of accumulating stale results.
    """

    mode: str
    requested_agent: str | None
    focus: str | None
    operator_message: str
    max_participants: int
    announce: bool

    # Aria's read of the colony, captured before any inference starts.
    colony: dict[str, Any]
    problems: list[str]
    participants: list[str]
    directives: dict[str, str]
    plan_reason: str

    # Parallel-safe collection of raw agent proposals.
    candidates: Annotated[list[AgentCandidate], operator.add]

    # Validation bookkeeping (single-writer nodes only).
    attempts: dict[str, int]
    finalized: dict[str, FinalDecision]
    retry_queue: list[AgentCandidate]

    # Commit bookkeeping.
    committed: list[str]
