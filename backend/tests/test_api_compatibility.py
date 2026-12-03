"""API compatibility tests: existing contracts still behave the same."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Import-time settings must not touch the real database during tests.
os.environ["AETHER_PERSISTENCE_ENABLED"] = "false"

from fastapi.testclient import TestClient

import app.main as main_module
from app.models import AgentAction, AgentDecision
from app.main import app


def fake_decision() -> AgentDecision:
    return AgentDecision(
        message="Grid stabilized.",
        reasoning="Power reserve recovered.",
        priority="high",
        action=AgentAction(type="reroute_power", target="power", intensity=50),
        created_at=datetime.now(timezone.utc).isoformat(),
        latency_ms=12,
    )


@pytest.fixture()
def client():
    return TestClient(app)


def test_liveness_and_state_contracts(client, monkeypatch):
    monkeypatch.setattr(main_module.engine, "agent_runner", lambda agent_id, message: fake_decision())

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    state = client.get("/api/state")
    assert state.status_code == 200
    payload = state.json()
    assert payload["sol"] == 14
    assert [agent["id"] for agent in payload["agents"]] == [
        "aria",
        "marcus",
        "elena",
        "david",
        "nova",
    ]


def test_agent_and_aria_message_contracts(client, monkeypatch):
    monkeypatch.setattr(main_module.engine, "agent_runner", lambda agent_id, message: fake_decision())

    response = client.post("/api/agents/message", json={"agent_id": "marcus", "message": "Power now."})
    assert response.status_code == 200
    body = response.json()
    assert body["agent_id"] == "marcus"
    assert body["decision"]["action"]["type"] == "reroute_power"
    assert body["snapshot"]["agents"]

    aria = client.post("/api/aria/message", json={"agent_id": "aria", "message": "Status."})
    assert aria.status_code == 200
    assert aria.json()["agent_id"] == "aria"


def test_simulation_and_persistence_routes_still_work(client):
    advance = client.post("/api/simulation/advance", json={"seconds": 60})
    assert advance.status_code == 200
    assert advance.json()["decision"] is None
    assert advance.json()["snapshot"]["elapsed_seconds"] >= 0

    persistence = client.get("/api/persistence")
    assert persistence.status_code == 200
    assert persistence.json() == {"enabled": False}

    orchestration = client.get("/api/orchestration")
    assert orchestration.status_code == 200
    body = orchestration.json()
    assert body["engine"] == "langgraph"
    assert set(body["nodes"]) == {"assess", "agent", "validate", "commit"}


def test_orchestrate_endpoint_is_additive(client, monkeypatch):
    sample = {
        "mode": "cycle",
        "participants": ["marcus"],
        "problems": [],
        "plan_reason": "stable",
        "committed": ["marcus"],
        "decisions": [
            {
                "agent_id": "marcus",
                "ok": True,
                "applied": True,
                "attempts": 1,
                "note": "applied",
                "errors": [],
                "error": None,
                "decision": fake_decision().model_dump(mode="json"),
            }
        ],
    }
    monkeypatch.setattr(main_module.orchestrator, "run_cycle", lambda *a, **k: sample)
    response = client.post("/api/simulation/orchestrate", json={"message": "Coordinate."})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["orchestration"]["participants"] == ["marcus"]
    assert body["snapshot"]["sol"] == 14
