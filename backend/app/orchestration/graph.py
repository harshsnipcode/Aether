"""LangGraph orchestration for AETHER.

Topology::

    START -> assess (Aria) --Send--> agent* -> validate
                                  ^              |
                                  |              +-- retry (bounded) --> agent
                                  |              +-- valid/rejected --> commit -> END
                                  +----------------------------------+

* Agent nodes run in parallel. They only build prompt context and call the
  shared LiteLLM gateway; they never change colony state. One validation node
  merges all proposals, one commit node applies the validated ones in canonical
  crew order, so parallel inference still has a single, deterministic writer.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from ..config import Settings
from ..models import AgentId, AgentDecision
from ..services.ollama_service import (
    OllamaError,
    OllamaModelNotFoundError,
    OllamaResponseError,
    OllamaUnavailableError,
)
from ..simulation.engine import ColonySimulation
from .nodes import assess_colony
from .state import AGENT_ORDER, AgentCandidate, FinalDecision, OrchestrationState
from .validation import sanitized_decision, validate_decision

logger = logging.getLogger(__name__)

_STATUS_ERRORS: dict[str, type[OllamaError]] = {
    "OllamaUnavailableError": OllamaUnavailableError,
    "OllamaModelNotFoundError": OllamaModelNotFoundError,
    "OllamaResponseError": OllamaResponseError,
}


class AetherOrchestrator:
    """Builds and runs the compiled LangGraph state machine."""

    def __init__(self, engine: ColonySimulation, settings: Settings) -> None:
        self.engine = engine
        self.settings = settings
        self.max_attempts = max(1, int(settings.orchestration_max_attempts))
        self.max_participants = max(1, int(settings.orchestration_max_parallel))
        self.last_run: dict[str, Any] | None = None
        self.graph = self._build()

    # --------------------------------------------------------------- topology
    def _build(self):
        builder = StateGraph(OrchestrationState)
        builder.add_node("assess", self._assess_node)
        builder.add_node("agent", self._agent_node)
        builder.add_node("validate", self._validate_node)
        builder.add_node("commit", self._commit_node)

        builder.add_edge(START, "assess")
        builder.add_conditional_edges(
            "assess", self._fan_out, {"agent": "agent", "end": END}
        )
        builder.add_edge("agent", "validate")
        builder.add_conditional_edges(
            "validate",
            self._route_after_validate,
            {"agent": "agent", "commit": "commit", "end": END},
        )
        builder.add_edge("commit", END)
        return builder.compile()

    def topology(self) -> dict[str, Any]:
        graph = self.graph.get_graph()
        return {
            "engine": "langgraph",
            "nodes": sorted(node for node in graph.nodes if node not in {"__start__", "__end__"}),
            "edges": len(graph.edges),
            "max_attempts": self.max_attempts,
            "max_parallel": self.max_participants,
        }

    # ------------------------------------------------------------------ nodes
    def _assess_node(self, state: OrchestrationState) -> dict[str, Any]:
        plan = assess_colony(
            self.engine.snapshot(),
            mode=state.get("mode", "direct"),
            requested_agent=state.get("requested_agent"),
            focus=state.get("focus"),
            operator_message=state.get("operator_message", ""),
            max_participants=state.get("max_participants", self.max_participants),
        )
        if state.get("announce"):
            detail = plan.reason
            if plan.problems:
                detail += " Problems: " + "; ".join(plan.problems)
            self.engine.note_system_event("Aria coordination", detail)
        return {
            "colony": plan.colony,
            "problems": plan.problems,
            "participants": plan.participants,
            "directives": plan.directives,
            "plan_reason": plan.reason,
            "attempts": {},
            "finalized": {},
            "retry_queue": [],
        }

    def _fan_out(self, state: OrchestrationState) -> list[Send] | str:
        directives = state.get("directives") or {}
        participants = state.get("participants") or []
        if not participants:
            return "end"
        return [
            Send(
                "agent",
                {
                    "agent_id": agent,
                    "attempt": 1,
                    "directive": directives.get(agent, state.get("operator_message", "")),
                },
            )
            for agent in participants
        ]

    def _agent_node(self, payload: dict[str, Any]) -> dict[str, Any]:
        agent_id = payload.get("agent_id", "aria")
        attempt = int(payload.get("attempt", 1))
        directive = payload.get("directive", "")
        candidate: AgentCandidate = {
            "agent_id": agent_id,
            "attempt": attempt,
            "directive": directive,
            "decision": None,
            "error": None,
            "error_type": None,
        }
        try:
            request = self.engine.build_agent_request(agent_id, directive)
            decision = self.engine.run_agent_inference(agent_id, request)
            candidate["decision"] = decision
        except OllamaError as exc:
            # Transport/model failures are not retried in a loop: a dead gateway
            # must surface immediately rather than stall the graph.
            candidate["error"] = str(exc)
            candidate["error_type"] = type(exc).__name__
        return {"candidates": [candidate]}

    def _validate_node(self, state: OrchestrationState) -> dict[str, Any]:
        attempts = dict(state.get("attempts") or {})
        finalized = dict(state.get("finalized") or {})
        retries: list[AgentCandidate] = []

        for candidate in state.get("candidates") or []:
            agent_id = candidate.get("agent_id", "")
            attempt = int(candidate.get("attempt", 1))
            if agent_id in finalized:
                continue
            # Ignore stale attempts from earlier supersteps.
            if attempt != attempts.get(agent_id, 1):
                continue

            if candidate.get("error"):
                message = candidate.get("error") or "inference failed"
                # A malformed model reply is worth one bounded retry; transport
                # failures and missing models are not.
                if (
                    candidate.get("error_type") == "OllamaResponseError"
                    and attempt < self.max_attempts
                ):
                    attempts[agent_id] = attempt + 1
                    retries.append(
                        {
                            "agent_id": agent_id,
                            "attempt": attempt + 1,
                            "directive": (
                                f"{candidate.get('directive', '')}\n\n"
                                f"[Aria validation feedback for attempt {attempt + 1}] "
                                "The previous reply was not valid JSON for the decision "
                                "schema. Reply with ONE JSON object only."
                            ),
                        }
                    )
                    continue
                finalized[agent_id] = FinalDecision(
                    agent_id=agent_id,
                    ok=False,
                    applied=False,
                    decision=None,
                    errors=[message],
                    note=None,
                    attempts=attempt,
                    error=message,
                    error_type=candidate.get("error_type"),
                )
                continue

            profile = self.engine.agents.get(agent_id)
            errors = validate_decision(
                agent_id,
                candidate.get("decision"),
                allowed_actions=profile.allowed_actions if profile else (),
            )
            if not errors:
                finalized[agent_id] = FinalDecision(
                    agent_id=agent_id,
                    ok=True,
                    applied=False,
                    decision=candidate.get("decision"),
                    errors=[],
                    note=None,
                    attempts=attempt,
                    error=None,
                )
                continue

            if attempt < self.max_attempts:
                attempts[agent_id] = attempt + 1
                feedback = "; ".join(errors)[:300]
                retries.append(
                    {
                        "agent_id": agent_id,
                        "attempt": attempt + 1,
                        "directive": (
                            f"{candidate.get('directive', '')}\n\n"
                            f"[Aria validation feedback for attempt {attempt + 1}] "
                            f"{feedback}. Use only your authorized action/target pairs, "
                            'or action.type "none" if no safe action exists.'
                        ),
                    }
                )
            else:
                detail = "; ".join(errors)
                finalized[agent_id] = FinalDecision(
                    agent_id=agent_id,
                    ok=False,
                    applied=False,
                    decision=sanitized_decision(candidate.get("decision"), detail),
                    errors=errors,
                    note=None,
                    attempts=attempt,
                    error=f"validation failed: {detail}",
                )
        return {"attempts": attempts, "finalized": finalized, "retry_queue": retries}

    def _route_after_validate(self, state: OrchestrationState) -> list[Send] | str:
        retries = state.get("retry_queue") or []
        if retries:
            return [Send("agent", retry) for retry in retries]
        if state.get("finalized"):
            return "commit"
        return "end"

    def _commit_node(self, state: OrchestrationState) -> dict[str, Any]:
        finalized = dict(state.get("finalized") or {})
        committed: list[str] = []
        for agent_id in AGENT_ORDER:
            outcome = finalized.get(agent_id)
            if not outcome:
                continue
            if outcome.get("ok") and outcome.get("decision") is not None:
                try:
                    note = self.engine.commit_agent_decision(agent_id, outcome["decision"])
                    outcome["note"] = note
                    outcome["applied"] = not note.startswith("REJECTED")
                    if outcome["applied"]:
                        committed.append(agent_id)
                    elif not outcome.get("errors"):
                        outcome["errors"] = [note]
                except Exception as exc:  # pragma: no cover - defensive commit guard
                    logger.exception("Commit failed for %s", agent_id)
                    outcome["errors"] = [*outcome.get("errors", []), str(exc)]
                    outcome["ok"] = False
                    outcome["applied"] = False
                    outcome["decision"] = sanitized_decision(
                        outcome.get("decision"), f"commit error: {exc}"
                    )
                    self.engine.note_validation_failure(agent_id, f"commit error: {exc}")
            else:
                detail = "; ".join(outcome.get("errors") or []) or "invalid decision"
                # Inference failures already produced an "AI link failure" event.
                if not outcome.get("error_type"):
                    self.engine.note_validation_failure(agent_id, detail)
        return {"finalized": finalized, "committed": committed}

    # --------------------------------------------------------------- runners
    def _invoke(self, initial: OrchestrationState) -> OrchestrationState:
        config = {"recursion_limit": 12 + self.max_attempts * 4}
        return self.graph.invoke(initial, config=config)  # type: ignore[return-value]

    def _report(self, state: OrchestrationState) -> dict[str, Any]:
        finalized = state.get("finalized") or {}
        decisions: list[dict[str, Any]] = []
        for agent_id in AGENT_ORDER:
            outcome = finalized.get(agent_id)
            if not outcome:
                continue
            decision = outcome.get("decision")
            decisions.append(
                {
                    "agent_id": agent_id,
                    "ok": bool(outcome.get("ok")),
                    "applied": bool(outcome.get("applied")),
                    "attempts": int(outcome.get("attempts", 1)),
                    "note": outcome.get("note"),
                    "errors": list(outcome.get("errors") or []),
                    "error": outcome.get("error"),
                    "decision": decision.model_dump(mode="json") if decision else None,
                }
            )
        return {
            "mode": state.get("mode", "direct"),
            "participants": list(state.get("participants") or []),
            "problems": list(state.get("problems") or []),
            "plan_reason": state.get("plan_reason", ""),
            "committed": list(state.get("committed") or []),
            "decisions": decisions,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "graph": self.topology(),
        }

    def run_single(self, agent_id: AgentId, operator_message: str) -> AgentDecision:
        """Run one addressed agent through the graph (used by the engine)."""
        started = time.perf_counter()
        state = self._invoke(
            {
                "mode": "direct",
                "requested_agent": agent_id,
                "operator_message": operator_message,
                "max_participants": 1,
                "announce": False,
                "candidates": [],
            }
        )
        self.last_run = self._report(state)
        self.last_run["duration_ms"] = round((time.perf_counter() - started) * 1000)

        outcome = (state.get("finalized") or {}).get(agent_id)
        if outcome is None:
            self.last_run["duration_ms"] = round((time.perf_counter() - started) * 1000)
            raise OllamaResponseError("orchestration produced no decision")
        if outcome.get("error") and outcome.get("decision") is None:
            error_type = _STATUS_ERRORS.get(str(outcome.get("error_type")), OllamaError)
            raise error_type(str(outcome.get("error")))
        decision = outcome.get("decision")
        if decision is None:
            raise OllamaResponseError("orchestration produced no usable decision")
        return decision

    def run_cycle(
        self,
        operator_message: str = "",
        *,
        focus: AgentId | None = None,
        max_participants: int | None = None,
    ) -> dict[str, Any]:
        """Aria-coordinated multi-agent cycle. Inference runs in parallel."""
        started = time.perf_counter()
        state = self._invoke(
            {
                "mode": "cycle",
                "requested_agent": None,
                "focus": focus,
                "operator_message": operator_message,
                "max_participants": max_participants or self.max_participants,
                "announce": True,
                "candidates": [],
            }
        )
        report = self._report(state)
        report["duration_ms"] = round((time.perf_counter() - started) * 1000)
        self.last_run = report
        return report
