"""Unit tests for the LangGraph orchestration layer (no network required)."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.models import AgentAction, AgentDecision, AIStatus
from app.orchestration import (
    AetherOrchestrator,
    assess_colony,
    validate_decision,
)
from app.services.ollama_service import OllamaError, OllamaResponseError, OllamaUnavailableError
from app.simulation.engine import ColonySimulation


def decision(
    action_type: str = "none",
    target: str = "none",
    intensity: float = 0,
    *,
    message: str = "Acknowledged, Command.",
    reasoning: str = "Routine assessment.",
    priority: str = "medium",
) -> AgentDecision:
    return AgentDecision(
        message=message,
        reasoning=reasoning,
        priority=priority,  # type: ignore[arg-type]
        action=AgentAction(
            type=action_type,  # type: ignore[arg-type]
            target=target,  # type: ignore[arg-type]
            intensity=intensity,
        ),
        created_at=datetime.now(timezone.utc).isoformat(),
        latency_ms=42,
    )


class ScriptedAI:
    """Deterministic stand-in for the LiteLLM-backed OllamaService."""

    def __init__(self, script=None):
        self.script = list(script or [])
        self.calls: list[dict] = []
        self.status = AIStatus(available=True, model_available=True, model="aether-qwen")

    def health(self) -> AIStatus:
        return self.status

    def generate_decision(self, **kwargs) -> AgentDecision:
        self.calls.append(kwargs)
        item = self.script.pop(0) if self.script else decision()
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item(kwargs)
        return item


def build(script=None, **overrides):
    ai = ScriptedAI(script)
    overrides.setdefault("persistence_enabled", False)
    overrides.setdefault("orchestration_max_attempts", 2)
    settings = Settings(**overrides)
    engine = ColonySimulation(ai, settings)
    orchestrator = AetherOrchestrator(engine, settings)
    engine.agent_runner = orchestrator.run_single
    return ai, engine, orchestrator


def test_graph_initializes_with_expected_topology():
    _ai, _engine, orchestrator = build()
    topology = orchestrator.topology()
    assert topology["engine"] == "langgraph"
    assert set(topology["nodes"]) == {"assess", "agent", "validate", "commit"}
    assert topology["max_attempts"] == 2


def test_state_initialization_and_aria_direct_routing():
    _ai, engine, _orchestrator = build()
    plan = assess_colony(
        engine.snapshot(),
        mode="direct",
        requested_agent="marcus",
        operator_message="Operator says: report power.",
    )
    assert plan.participants == ["marcus"]
    assert plan.directives["marcus"] == "Operator says: report power."
    assert "MARCUS" in plan.reason or "Marcus" in plan.reason
    assert plan.colony["sol"] == engine.sol


def test_agent_node_generates_and_commits_a_valid_decision():
    ai, engine, _orchestrator = build(
        [decision("reroute_power", "power", 50, message="Shedding non-critical loads.")]
    )
    before = engine.resources.energy
    result = engine.send_message("marcus", "Power reserve is low.")
    assert result.action.type == "reroute_power"
    assert len(ai.calls) == 1
    assert engine.resources.energy > before
    assert any(event.title == "Action executed" for event in engine.events)
    assert any(event.kind == "decision" for event in engine.events)


def test_aria_routes_an_event_to_the_facility_owner():
    ai, engine, _orchestrator = build(
        [decision("reroute_power", "power", 40, message="Emergency load shedding.")]
    )
    snapshot = engine.trigger_event("dust_storm")
    assert snapshot.active_event is not None
    assert snapshot.active_event.code == "dust_storm"
    assert len(ai.calls) == 1
    assert "MARCUS" in ai.calls[0]["system_prompt"]
    assert engine.agents["marcus"].last_action == "reroute_power"


def test_invalid_decision_is_retried_then_valid_decision_applies():
    ai, engine, orchestrator = build(
        [
            decision("boost_oxygen", "oxygen", 60, message="Unauthorized attempt."),
            decision("reroute_power", "power", 40, message="Corrected action."),
        ]
    )
    oxygen_before = engine.resources.oxygen
    result = engine.send_message("marcus", "Restore the grid.")
    assert len(ai.calls) == 2
    assert result.action.type == "reroute_power"
    assert engine.resources.oxygen == oxygen_before
    assert orchestrator.last_run["decisions"][0]["attempts"] == 2


def test_retries_are_bounded_and_invalid_action_is_never_applied():
    ai, engine, orchestrator = build(
        [
            decision("boost_oxygen", "oxygen", 60, message="Still unauthorized."),
            decision("boost_oxygen", "oxygen", 60, message="Still unauthorized."),
        ]
    )
    energy_before = engine.resources.energy
    oxygen_before = engine.resources.oxygen
    result = engine.send_message("marcus", "Restore the grid.")
    assert len(ai.calls) == 2  # exactly max_attempts, never indefinite
    assert result.action.type == "none"
    assert engine.resources.energy == energy_before
    assert engine.resources.oxygen == oxygen_before
    assert any(event.title == "Decision rejected" for event in engine.events)
    outcome = orchestrator.last_run["decisions"][0]
    assert outcome["ok"] is False
    assert outcome["applied"] is False
    assert outcome["attempts"] == 2


def test_litellm_failure_surfaces_as_ollama_error():
    _ai, engine, _orchestrator = build([OllamaUnavailableError("gateway unreachable")])
    with pytest.raises(OllamaError):
        engine.send_message("marcus", "Status?")
    assert any(event.title == "AI link failure" for event in engine.events)


def test_malformed_response_is_retried_once_then_succeeds():
    ai, engine, _orchestrator = build(
        [
            OllamaResponseError("could not parse decision"),
            decision("reroute_power", "power", 40, message="Recovered."),
        ]
    )
    result = engine.send_message("marcus", "Status?")
    assert len(ai.calls) == 2
    assert result.action.type == "reroute_power"


def test_validation_rejects_unauthorized_and_unsafe_proposals():
    profile = {"allowed_actions": ("none", "reroute_power", "repair_module")}
    unauthorized = decision("boost_oxygen", "oxygen", 50)
    assert validate_decision("marcus", unauthorized, **profile)
    unsafe = decision("reroute_power", "food", 50)
    assert validate_decision("marcus", unsafe, **profile)
    safe = decision("reroute_power", "power", 50)
    assert validate_decision("marcus", safe, **profile) == []
    empty = decision("none", "none", 0, message="   ")
    assert validate_decision("marcus", empty, **profile)


def test_parallel_cycle_runs_selected_agents_and_commits_in_order():
    def by_role(kwargs):
        prompt = kwargs["system_prompt"]
        if "MARCUS" in prompt:
            return decision("reroute_power", "power", 80, message="Shedding loads.")
        if "DAVID" in prompt:
            return decision("boost_oxygen", "oxygen", 70, message="Oxygen boost.")
        if "NOVA" in prompt:
            return decision("ration_water", "water", 60, message="Rationing water.")
        return decision()

    ai, engine, orchestrator = build([by_role, by_role, by_role])
    engine.resources.energy = 12
    engine.resources.oxygen = 18
    engine.resources.water = 15

    report = orchestrator.run_cycle("Coordinate the shortages.")
    assert set(report["participants"]) == {"marcus", "david", "nova"}
    assert set(report["committed"]) == {"marcus", "david", "nova"}
    assert len(ai.calls) == 3
    assert [d["agent_id"] for d in report["decisions"]] == ["marcus", "david", "nova"]
    assert all(d["applied"] for d in report["decisions"])
    assert engine.resources.oxygen > 18
    assert engine.resources.water > 15
    assert any(event.title == "Aria coordination" for event in engine.events)


def test_validated_decision_is_persisted_to_sqlite(tmp_path):
    db_path = str(tmp_path / "aether.db")
    _ai, engine, _orchestrator = build(
        [decision("reroute_power", "power", 50, message="Persist me.")],
        persistence_enabled=True,
        db_path=db_path,
    )
    engine.send_message("marcus", "Power status.")
    stats = engine.store.stats()
    assert stats["decisions_logged"] == 1
    assert stats["events_logged"] > 0


def test_engine_falls_back_to_legacy_path_without_orchestrator():
    ai = ScriptedAI([decision("reroute_power", "power", 30, message="Legacy.")])
    engine = ColonySimulation(ai, Settings(persistence_enabled=False))
    assert engine.agent_runner is None
    result = engine.send_message("marcus", "Power status.")
    assert result.action.type == "reroute_power"
    assert len(ai.calls) == 1
