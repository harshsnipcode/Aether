"""Fast unit tests for the safety-critical simulation logic (no network needed)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.models import AgentAction, AIStatus
from app.simulation.engine import ColonySimulation


class OfflineAI:
    def __init__(self):
        self.status = AIStatus(available=False, model_available=False, error="offline")

    def health(self):
        return self.status

    def generate_decision(self, **_kwargs):
        raise RuntimeError("AI is intentionally offline in unit tests")


def make_engine() -> ColonySimulation:
    return ColonySimulation(OfflineAI(), Settings())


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


def test_event_can_be_cleared_without_ai():
    engine = make_engine()
    engine.trigger_event("clear")
    snap = engine.snapshot()
    assert snap.active_event is None
    assert len(snap.agents) == 5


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
