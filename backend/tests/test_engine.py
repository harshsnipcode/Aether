"""Fast unit tests for the safety-critical simulation logic (no network needed)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.models import AgentAction, AgentDecision, AIStatus
from app.simulation.engine import ColonySimulation


class OfflineAI:
    def __init__(self):
        self.status = AIStatus(available=False, model_available=False, error="offline")

    def health(self):
        return self.status

    def generate_decision(self, **_kwargs):
        raise RuntimeError("AI is intentionally offline in unit tests")


def make_engine(**settings_overrides) -> ColonySimulation:
    overrides = {"persistence_enabled": False, **settings_overrides}
    return ColonySimulation(OfflineAI(), Settings(**overrides))


def test_initial_state_is_coherent():
    engine = make_engine()
    snapshot = engine.snapshot()
    assert snapshot.sol == 14
    assert snapshot.clock == "06:42"
    assert snapshot.status in ("NOMINAL", "CAUTION", "CRITICAL")
    assert 0 <= snapshot.resources.oxygen <= 100


def test_schema_rejects_unknown_facility():
    with pytest.raises(ValueError):
        AgentAction(type="repair_module", target="nuclear_core", intensity=100)


def test_engine_rejects_unvalidated_action_without_state_change():
    # model_construct simulates a malformed payload slipping past the schema.
    engine = make_engine()
    before = engine.resources.model_dump()
    hostile = AgentAction.model_construct(
        type="repair_module", target="nuclear_core", intensity=100, reason=""
    )
    note = engine.apply_action(hostile)
    assert "REJECTED" in note
    assert engine.resources.model_dump() == before


def test_valid_action_is_bounded_and_applied():
    engine = make_engine()
    before = engine.resources.energy
    note = engine.apply_action(
        AgentAction(type="boost_oxygen", target="oxygen", intensity=100)
    )
    assert "applied" in note
    assert engine.resources.energy < before
    assert engine.resources.oxygen <= 100


def test_requires_grid_energy_for_physical_work():
    engine = make_engine()
    engine.resources.energy = 1
    before = engine.resources.model_dump()
    note = engine.apply_action(
        AgentAction(type="repair_module", target="habitat", intensity=90)
    )
    assert "REJECTED" in note
    assert engine.resources.model_dump() == before


def test_advancing_time_consumes_resources():
    engine = make_engine()
    before = engine.snapshot()
    after = engine.advance(600)
    assert after.elapsed_seconds == before.elapsed_seconds + 600
    assert after.resources.oxygen < before.resources.oxygen


def test_drained_colony_can_bootstrap_power_at_zero_energy():
    engine = make_engine()
    engine.resources.energy = 0
    engine.resources.oxygen = 0
    before = engine.resources.energy
    note = engine.apply_action(
        AgentAction(type="reroute_power", target="power", intensity=100)
    )
    assert "applied" in note
    assert engine.resources.energy > before
    # With power recovered, life support can be boosted again.
    boost = engine.apply_action(
        AgentAction(type="boost_oxygen", target="oxygen", intensity=100)
    )
    assert "applied" in boost
    assert engine.resources.oxygen > 0


def test_advance_recovers_power_and_never_strands_the_colony():
    engine = make_engine()
    engine.resources.energy = 0
    engine.advance(600)
    assert engine.resources.energy > 0


def test_rover_can_unload_supply_pod_food_target():
    engine = make_engine()
    engine.resources.food = 10
    engine.resources.energy = 60
    note = engine.apply_action(
        AgentAction(type="dispatch_rover", target="food", intensity=100)
    )
    assert "applied" in note
    assert engine.resources.food > 10


def test_action_guide_marks_recovery_available_at_zero_energy():
    engine = make_engine()
    engine.resources.energy = 0
    marcus_guide = engine._action_guide(engine.agents["marcus"])
    power = next(
        row
        for action in marcus_guide
        if action["type"] == "reroute_power"
        for row in action["targets"]
        if row["target"] == "power"
    )
    assert power["available"] is True
    david_guide = engine._action_guide(engine.agents["david"])
    boost = next(
        row
        for action in david_guide
        if action["type"] == "boost_oxygen"
        for row in action["targets"]
        if row["target"] == "oxygen"
    )
    assert boost["available"] is False


def test_event_can_be_cleared_without_ai():
    engine = make_engine()
    engine.trigger_event("clear")
    snap = engine.snapshot()
    assert snap.active_event is None
    assert len(snap.agents) == 5


def test_state_survives_restart_with_sqlite(tmp_path):
    db_path = str(tmp_path / "aether.db")
    settings = Settings(persistence_enabled=True, db_path=db_path)
    first = ColonySimulation(OfflineAI(), settings)
    first.apply_action(AgentAction(type="boost_oxygen", target="oxygen", intensity=100))
    first.agents["david"].memory.append("persisted memory entry")
    first.trigger_event("clear")
    first._save_state()
    expected = first.snapshot()

    second = ColonySimulation(OfflineAI(), settings)
    restored = second.snapshot()
    assert restored.elapsed_seconds == expected.elapsed_seconds
    assert restored.resources.oxygen == expected.resources.oxygen
    assert "persisted memory entry" in second.agents["david"].memory
    assert any(event.title == "Event cleared" for event in second.events)
    stats = second.store.stats()
    assert stats["saved_at"] is not None
    assert stats["events_logged"] > 0


def test_agent_decisions_are_logged_to_sqlite(tmp_path):
    settings = Settings(persistence_enabled=True, db_path=str(tmp_path / "aether.db"))
    engine = ColonySimulation(OfflineAI(), settings)
    decision = AgentDecision(
        message="Routing power to the reserve.",
        reasoning="Energy is below threshold.",
        priority="high",
        action=AgentAction(type="reroute_power", target="power", intensity=75),
        created_at="2026-01-01T00:00:00+00:00",
        latency_ms=1234,
    )
    engine._apply_decision("marcus", decision)
    stats = engine.store.stats()
    assert stats["decisions_logged"] == 1
    assert stats["events_logged"] >= 1


def test_reset_restores_fresh_colony_and_clears_logs(tmp_path):
    settings = Settings(persistence_enabled=True, db_path=str(tmp_path / "aether.db"))
    engine = ColonySimulation(OfflineAI(), settings)
    engine.apply_action(AgentAction(type="reroute_power", target="power", intensity=100))
    engine.reset()

    snapshot = engine.snapshot()
    assert snapshot.resources.oxygen == 86.2
    assert snapshot.resources.energy == 72.6
    assert engine.events[0].title == "Colony reset"
    assert engine.store.stats()["decisions_logged"] == 0

    restarted = ColonySimulation(OfflineAI(), settings)
    assert restarted.snapshot().resources.energy == 72.6
    assert restarted.events[0].title == "Colony reset"


def test_agent_prompts_only_advertise_their_own_actions():
    from app.agents import build_default_agents

    agents = build_default_agents()
    marcus = agents["marcus"].system_prompt()
    assert "reroute_power -> power" in marcus
    assert "boost_oxygen" not in marcus
    david = agents["david"].system_prompt()
    assert "boost_oxygen" in david
    assert "reroute_power" not in david


def test_multi_agent_snapshot_and_permissions():
    engine = make_engine()
    snap = engine.snapshot()
    ids = [a.id for a in snap.agents]
    assert ids == ["aria", "marcus", "elena", "david", "nova"]
    assert snap.aria.id == "aria"
    # Marcus cannot boost oxygen; engine must reject.
    marcus = engine.agents["marcus"]
    before = engine.resources.model_dump()
    note = engine.apply_action(AgentAction(type="boost_oxygen", target="oxygen", intensity=50), agent=marcus)
    assert "REJECTED" in note
    assert engine.resources.model_dump() == before
