"""Authoritative AETHER simulation engine.

The model may *request* an action, but this engine is the only place where colony
state changes. Every AI action passes through an explicit allow-list, numeric
bounds, and resource preconditions before it can affect the colony.
"""

from __future__ import annotations

import itertools
import threading
from datetime import datetime, timezone
from typing import Any

from ..agents import AgentProfile, build_default_agents
from ..config import Settings
from ..models import (
    ActiveEvent,
    AgentAction,
    AgentDecision,
    AgentId,
    AgentStatus,
    AIStatus,
    AriaStatus,
    ColonyEvent,
    ColonyStatus,
    Resources,
    SimulationSnapshot,
)
from ..services.ollama_service import OllamaError, OllamaService


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, value)), 2)


EVENT_LIBRARY: dict[str, dict[str, Any]] = {
    "dust_storm": {
        "title": "Dust front inbound",
        "detail": "A regional dust front is cutting solar yield across the array.",
        "severity": "warning",
        "facility": "power",
        "effects": {"energy": -11, "water": -1.5},
        "brief": "Dust front is degrading solar generation. Protect the power reserve.",
    },
    "oxygen_leak": {
        "title": "Habitat O2 leak",
        "detail": "pressure drop detected in the oxygen processing loop.",
        "severity": "critical",
        "facility": "oxygen",
        "effects": {"oxygen": -15, "morale": -3, "habitat": -2},
        "brief": "Critical oxygen loss in the processing loop. Stabilise life support.",
    },
    "power_surge": {
        "title": "Grid surge",
        "detail": "Voltage spike reported at the main distribution node.",
        "severity": "critical",
        "facility": "power",
        "effects": {"energy": -13, "habitat": -3},
        "brief": "Grid surge at the main distribution node. Contain the damage.",
    },
    "water_contamination": {
        "title": "Water purity alert",
        "detail": "Purifier membrane contamination detected in reservoir B.",
        "severity": "warning",
        "facility": "water",
        "effects": {"water": -14},
        "brief": "Reservoir B purity is falling. Decide on water handling.",
    },
    "comms_blackout": {
        "title": "Comms degradation",
        "detail": "Uplink signal weakened by atmospheric interference.",
        "severity": "warning",
        "facility": "comms",
        "effects": {"morale": -2},
        "brief": "The comms uplink is degraded. Restore contact with orbit.",
    },
    "supply_drop": {
        "title": "Supply pod recovered",
        "detail": "Resupply pod landed on target and has been secured by a rover.",
        "severity": "info",
        "facility": "food",
        "effects": {"food": 12, "water": 8, "energy": 4},
        "brief": "A resupply pod was recovered. Report the outcome to Command.",
    },
}

AUTO_EVENT_CYCLE = itertools.cycle(
    ["dust_storm", "oxygen_leak", "water_contamination", "power_surge", "comms_blackout", "supply_drop"]
)


class ColonySimulation:
    def __init__(self, ai: OllamaService, settings: Settings) -> None:
        self.ai = ai
        self.settings = settings
        self._lock = threading.RLock()

        self.elapsed_seconds = settings.simulation_start_seconds
        self.start_sol = settings.simulation_start_sol
        self.resources = Resources(water=78.4, oxygen=86.2, food=64.8, energy=72.6)
        self.habitat_integrity = 96.4
        self.morale = 88.1
        self.active_event: ActiveEvent | None = None
        self.agents: dict[AgentId, AgentProfile] = build_default_agents()
        self.ai_status = AIStatus(model=settings.ollama_model)
        self.tick_count = 0
        self._event_seq = 0
        self._brief_queue: list[tuple[AgentId, str]] = []
        self._brief_signal = threading.Event()
        self._brief_worker: threading.Thread | None = None
        self.events: list[ColonyEvent] = [
            self._make_event("info", "Colony systems online", "All primary habitats reporting nominal."),
            self._make_event("info", "Sol 014 begun", "Dawn cycle complete. Solar array tracking the sun."),
        ]
        self.refresh_ai_status()

    # ------------------------------------------------------------------ helpers
    def _clock(self) -> str:
        seconds = self.elapsed_seconds % 86400
        return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}"

    @property
    def sol(self) -> int:
        return self.start_sol + self.elapsed_seconds // 86400

    def _make_event(self, kind: str, title: str, detail: str, facility: str = "none") -> ColonyEvent:
        self._event_seq += 1
        return ColonyEvent(
            id=f"evt-{self._event_seq:04d}",
            sol=self.sol,
            clock=self._clock(),
            kind=kind,  # type: ignore[arg-type]
            title=title,
            detail=detail,
            facility=facility,  # type: ignore[arg-type]
        )

    @staticmethod
    def _append(events: list[ColonyEvent], event: ColonyEvent) -> None:
        events.insert(0, event)
        del events[30:]

    def _status(self) -> ColonyStatus:
        values = [
            self.resources.water,
            self.resources.oxygen,
            self.resources.food,
            self.resources.energy,
            self.habitat_integrity,
        ]
        if min(values) < 25 or (self.active_event and self.active_event.severity == "critical"):
            return "CRITICAL"
        if min(values) < 45 or any(e.severity == "warning" for e in [self.active_event] if e):
            return "CAUTION"
        return "NOMINAL"

    def _telemetry(self) -> dict[str, Any]:
        return {
            "sol": self.sol,
            "clock": self._clock(),
            "status": self._status(),
            "resources": {k: round(v, 1) for k, v in self.resources.model_dump().items()},
            "habitat_integrity": round(self.habitat_integrity, 1),
            "morale": round(self.morale, 1),
            "active_event": self.active_event.model_dump() if self.active_event else None,
        }

    def _set_ai_error(self, exc: OllamaError) -> None:
        self.ai_status = AIStatus(
            available=False,
            model_available=False,
            model=self.settings.ollama_model,
            error=str(exc),
        )

    def _agent(self, agent_id: AgentId) -> AgentProfile:
        agent = self.agents.get(agent_id)
        if not agent:
            raise ValueError(f"Unknown agent: {agent_id}")
        return agent

    def _agent_statuses(self) -> list[AgentStatus]:
        return [self.agents[aid].to_status() for aid in ("aria", "marcus", "elena", "david", "nova")]

    @property
    def aria_status(self) -> AriaStatus:
        a = self.agents["aria"]
        data = a.to_status().model_dump()
        data["last_decision"] = a.last_message
        return AriaStatus(**data)

    # ------------------------------------------------------- validated actions
    def apply_action(self, action: AgentAction, *, agent: AgentProfile | None = None) -> str:
        """Validate and apply an AI-proposed action. Returns an audit note.

        This is a deliberate safety boundary: the model can only select a known
        action type, a known facility, and a bounded intensity. Unknown targets,
        impossible actions and unmet preconditions are rejected and logged.
        """
        valid_targets: dict[str, tuple[str, ...]] = {
            "reroute_power": ("power", "habitat", "comms", "lab", "greenhouse"),
            "ration_water": ("water", "greenhouse", "habitat"),
            "dispatch_rover": ("rover", "greenhouse", "lab", "habitat", "water"),
            "repair_module": ("habitat", "oxygen", "water", "power", "comms"),
            "boost_oxygen": ("oxygen", "habitat"),
            "conserve_food": ("food", "habitat"),
        }
        label = action.type.replace("_", " ").title()
        if action.type == "none":
            return "no physical action"

        if agent and action.type not in agent.allowed_actions:
            note = f"REJECTED {agent.name} unauthorized action {action.type}."
            self._append(self.events, self._make_event("system", "Action blocked", note, action.target))
            return note

        if action.type not in valid_targets or action.target not in valid_targets[action.type]:
            note = f"REJECTED unsafe {label} request (type={action.type}, target={action.target})."
            self._append(self.events, self._make_event("system", "Action blocked", note))
            return note

        intensity = _clamp(action.intensity)
        if intensity < 1:
            return f"{label} skipped (intensity below threshold)."

        # Preconditions: physical work spends energy, so an empty grid blocks it.
        if self.resources.energy < 4 and action.type in {"reroute_power", "repair_module", "dispatch_rover", "boost_oxygen"}:
            note = f"REJECTED {label}: insufficient grid energy."
            self._append(self.events, self._make_event("system", "Action blocked", note))
            return note

        r = self.resources
        if action.type == "reroute_power":
            r.energy = _clamp(r.energy - intensity * 0.04)
            if action.target == "habitat":
                self.habitat_integrity = _clamp(self.habitat_integrity + intensity * 0.05)
            elif action.target in ("comms", "lab", "greenhouse"):
                self.morale = _clamp(self.morale + intensity * 0.015)
        elif action.type == "ration_water":
            r.water = _clamp(r.water + intensity * 0.025)
            self.morale = _clamp(self.morale - intensity * 0.01)
        elif action.type == "dispatch_rover":
            r.energy = _clamp(r.energy - intensity * 0.018)
            if action.target == "greenhouse":
                r.food = _clamp(r.food + intensity * 0.03)
            elif action.target == "water":
                r.water = _clamp(r.water + intensity * 0.02)
            self.morale = _clamp(self.morale + intensity * 0.01)
        elif action.type == "repair_module":
            r.energy = _clamp(r.energy - intensity * 0.03)
            target_attribute = {
                "habitat": "habitat_integrity",
                "oxygen": "oxygen",
                "water": "water",
                "power": "energy",
                "comms": "morale",
            }[action.target]
            current = getattr(self, target_attribute) if hasattr(self, target_attribute) else getattr(r, target_attribute)
            improved = _clamp(current + intensity * 0.05)
            if hasattr(self, target_attribute):
                setattr(self, target_attribute, improved)
            else:
                setattr(r, target_attribute, improved)
        elif action.type == "boost_oxygen":
            r.energy = _clamp(r.energy - intensity * 0.02)
            r.oxygen = _clamp(r.oxygen + intensity * 0.045)
        elif action.type == "conserve_food":
            r.food = _clamp(r.food + intensity * 0.02)
            self.morale = _clamp(self.morale - intensity * 0.008)

        note = f"{label} applied to {action.target} at {intensity:.0f}%"
        self._append(self.events, self._make_event("system", "Action executed", note, action.target))
        return note

    # --------------------------------------------------------------- AI bridge
    def ask_agent(self, agent_id: AgentId, operator_message: str) -> AgentDecision:
        with self._lock:
            agent = self._agent(agent_id)
            agent.status = "BUSY"
            telemetry = self._telemetry()
            relevant_events = [
                e.model_dump()
                for e in self.events[:6]
                if e.facility in agent.focus_facilities or e.facility == "none" or e.kind in ("decision", "system")
            ][:5]
            request = {
                "system_prompt": agent.system_prompt(),
                "state": telemetry,
                "active_event": telemetry["active_event"],
                "recent_events": relevant_events,
                "memory": list(agent.memory[-6:]),
                "operator_message": operator_message,
            }
        try:
            decision = self.ai.generate_decision(**request)
        except OllamaError as exc:
            with self._lock:
                self._set_ai_error(exc)
                self.agents[agent_id].status = "ALERT" if self.active_event else "ONLINE"
                self._append(self.events, self._make_event("system", "AI link failure", f"{self.agents[agent_id].name}: {exc}"))
            raise
        with self._lock:
            self.ai_status = AIStatus(
                available=True,
                model_available=True,
                model=self.settings.ollama_model,
                latency_ms=decision.latency_ms,
            )
            self._apply_decision(agent_id, decision)
        return decision

    def _ask_aria(self, operator_message: str) -> AgentDecision:
        return self.ask_agent("aria", operator_message)

    def _apply_decision(self, agent_id: AgentId, decision: AgentDecision) -> None:
        agent = self._agent(agent_id)
        note = self.apply_action(decision.action, agent=agent)
        agent.last_message = decision.message[:400]
        agent.last_reasoning = decision.reasoning[:300]
        agent.last_priority = decision.priority
        agent.last_action = decision.action.type
        agent.status = (
            "ALERT"
            if decision.priority in ("high", "critical") or (self.active_event and self.active_event.severity == "critical")
            else "FOCUSED"
            if decision.action.type != "none"
            else "ONLINE"
        )
        memory_entry = f"[{self._clock()}] {decision.message[:120]} ({note})"
        agent.memory.append(memory_entry)
        del agent.memory[:-12]
        self._append(
            self.events,
            self._make_event("decision", agent.name, f"{decision.message} [{note}]", decision.action.target),
        )

    def _apply_effects(self, effects: dict[str, float]) -> None:
        for key, amount in effects.items():
            if key == "habitat":
                self.habitat_integrity = _clamp(self.habitat_integrity + amount)
            elif key == "morale":
                self.morale = _clamp(self.morale + amount)
            elif key in self.resources.model_fields:
                setattr(self.resources, key, _clamp(getattr(self.resources, key) + amount))

    # ------------------------------------------------------------ public API
    def snapshot(self) -> SimulationSnapshot:
        with self._lock:
            statuses = self._agent_statuses()
            aria_data = self.agents["aria"].to_status().model_dump()
            aria_data["last_decision"] = self.agents["aria"].last_message
            aria = AriaStatus(**aria_data)
            return SimulationSnapshot(
                sol=self.sol,
                clock=self._clock(),
                elapsed_seconds=self.elapsed_seconds,
                status=self._status(),
                resources=self.resources.model_copy(),
                habitat_integrity=round(self.habitat_integrity, 1),
                morale=round(self.morale, 1),
                active_event=self.active_event,
                events=list(self.events[:14]),
                agents=statuses,
                aria=aria,
                ai=self.ai_status.model_copy(),
            )

    def health(self) -> AIStatus:
        with self._lock:
            return self.ai_status.model_copy()

    def refresh_ai_status(self) -> AIStatus:
        status = self.ai.health()
        with self._lock:
            self.ai_status = status
        return status

    def advance(self, seconds: int) -> SimulationSnapshot:
        with self._lock:
            self.elapsed_seconds += seconds
            self.tick_count += 1
            minutes = seconds / 60.0
            stress = 1.45 if self.active_event and self.active_event.severity == "critical" else 1.0
            r = self.resources
            r.oxygen = _clamp(r.oxygen - 0.32 * minutes * stress)
            r.water = _clamp(r.water - 0.26 * minutes * stress)
            r.food = _clamp(r.food - 0.13 * minutes * stress)
            r.energy = _clamp(r.energy - 0.22 * minutes * stress)
            self.habitat_integrity = _clamp(
                self.habitat_integrity + (0.04 if not self.active_event else -0.12) * minutes
            )
            self.morale = _clamp(
                self.morale + (0.03 if self._status() == "NOMINAL" else -0.06) * minutes
            )
            if self.tick_count % max(1, self.settings.auto_event_interval_ticks) == 0 and not self.active_event:
                event = self._trigger_event_locked(next(AUTO_EVENT_CYCLE))
                if event:
                    owner = self._event_owner(event["facility"])
                    self.queue_brief(owner, f"Status briefing. Current situation: {event['brief']}")
            return self.snapshot()

    def queue_brief(self, agent_id: AgentId, message: str) -> None:
        """Queue an AI brief on a background worker so simulation ticks stay fast."""
        with self._lock:
            self._brief_queue.append((agent_id, message))
        self._ensure_brief_worker()
        self._brief_signal.set()

    def _ensure_brief_worker(self) -> None:
        if self._brief_worker and self._brief_worker.is_alive():
            return
        self._brief_worker = threading.Thread(target=self._brief_loop, name="aether-agent-brief", daemon=True)
        self._brief_worker.start()

    def _brief_loop(self) -> None:
        while True:
            self._brief_signal.wait(timeout=1.0)
            self._brief_signal.clear()
            while True:
                with self._lock:
                    item = self._brief_queue.pop(0) if self._brief_queue else None
                if item is None:
                    break
                agent_id, message = item
                try:
                    self.ask_agent(agent_id, message)
                except OllamaError:
                    continue
                except Exception as exc:  # pragma: no cover - defensive worker guard
                    with self._lock:
                        self._set_ai_error(OllamaError(str(exc)))

    def _trigger_event_locked(self, kind: str) -> dict[str, Any] | None:
        definition = EVENT_LIBRARY.get(kind)
        if not definition:
            return None
        self.active_event = ActiveEvent(
            code=kind,
            title=definition["title"],
            detail=definition["detail"],
            severity=definition["severity"],  # type: ignore[arg-type]
            facility=definition["facility"],  # type: ignore[arg-type]
            started_at=self._clock(),
        )
        self._apply_effects(definition["effects"])
        self._append(
            self.events,
            self._make_event(
                definition["severity"],
                definition["title"],
                definition["detail"],
                definition["facility"],
            ),
        )
        return definition

    def _event_owner(self, facility: str) -> AgentId:
        mapping = {
            "power": "marcus",
            "lab": "elena",
            "oxygen": "david",
            "habitat": "david",
            "water": "nova",
            "food": "nova",
            "greenhouse": "nova",
            "comms": "aria",
            "rover": "marcus",
            "none": "aria",
        }
        return mapping.get(facility, "aria")  # type: ignore[return-value]

    def trigger_event(self, kind: str) -> SimulationSnapshot:
        with self._lock:
            if kind == "clear":
                self.active_event = None
                for agent in self.agents.values():
                    if agent.status == "ALERT":
                        agent.status = "ONLINE"
                self._append(self.events, self._make_event("info", "Event cleared", "Colony returned to nominal operations."))
                return self.snapshot()
            definition = self._trigger_event_locked(kind)
            if not definition:
                raise ValueError(f"Unknown event: {kind}")
            owner = self._event_owner(definition["facility"])
            message = f"Emergency briefing: {definition['brief']}"
        self.ask_agent(owner, message)
        return self.snapshot()

    def send_message(self, agent_id: AgentId, text: str) -> AgentDecision:
        text = text.strip()
        if not text:
            raise ValueError("Message cannot be empty.")
        with self._lock:
            agent = self._agent(agent_id)
            self._append(self.events, self._make_event("info", f"Command → {agent.name}", text[:240], agent.facility))
        return self.ask_agent(agent_id, f"Operator says: {text}")
