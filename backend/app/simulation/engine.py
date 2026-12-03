"""Authoritative AETHER simulation engine.

The model may *request* an action, but this engine is the only place where colony
state changes. Every AI action passes through an explicit allow-list, numeric
bounds, and resource preconditions before it can affect the colony.
"""

from __future__ import annotations

import itertools
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Callable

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
from ..services.storage import ColonyStore

logger = logging.getLogger(__name__)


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

# Human-readable effects shown to the model next to every action it may take.
# The boolean marks actions that draw on the grid and therefore need >=4 energy.
ACTION_GUIDE: dict[str, dict[str, tuple[str, bool]]] = {
    "reroute_power": {
        "power": ("RESTORE ENERGY: +18 energy at 100%; always available, even at 0 energy (small morale/integrity cost)", False),
        "habitat": ("spend 3 energy to reinforce habitat integrity (+6)", True),
        "comms": ("spend 3 energy to boost comms morale (+2)", True),
        "lab": ("spend 3 energy to boost lab morale (+2)", True),
        "greenhouse": ("spend 3 energy to boost greenhouse morale (+2)", True),
    },
    "boost_oxygen": {
        "oxygen": ("raise oxygen +12 at 100%, costs 2 energy; needs >=4 energy", True),
        "habitat": ("raise oxygen +12 at 100%, costs 2 energy; needs >=4 energy", True),
    },
    "repair_module": {
        "power": ("repair grid capacity: +12 energy at 100%; always available, even at 0 energy", False),
        "oxygen": ("repair the oxygen loop: +9 oxygen at 100%, costs 2.5 energy; needs >=4 energy", True),
        "water": ("repair the water recycler: +9 water at 100%, costs 2.5 energy; needs >=4 energy", True),
        "habitat": ("seal habitat breaches: +9 integrity at 100%, costs 2.5 energy; needs >=4 energy", True),
        "comms": ("restore comms: +6 morale at 100%, costs 2.5 energy; needs >=4 energy", True),
    },
    "dispatch_rover": {
        "food": ("unload the recovered supply pod: +7 food, +3 water, +3 energy at 100%; needs >=4 energy", True),
        "greenhouse": ("harvest greenhouse: +4 food at 100%; needs >=4 energy", True),
        "water": ("extract ice: +3 water at 100%; needs >=4 energy", True),
        "lab": ("run a field survey (small morale gain); needs >=4 energy", True),
        "habitat": ("haul supplies to the habitat (+3 integrity); needs >=4 energy", True),
        "rover": ("service the rover (small morale gain); needs >=4 energy", True),
    },
    "ration_water": {
        "water": ("rationing recovers +3 water at 100% (small morale cost)", False),
        "greenhouse": ("redirect water to crops: +3 water at 100% (small morale cost)", False),
        "habitat": ("emergency water reserve: +3 water at 100% (small morale cost)", False),
    },
    "conserve_food": {
        "food": ("strict food conservation: +3 food at 100% (small morale cost)", False),
        "habitat": ("tighter food discipline: +3 food at 100% (small morale cost)", False),
    },
}

# Facility targets the engine will accept for each action type. Kept at module
# level so the orchestration validation stage can apply the same allow-list
# before a decision ever reaches the authoritative engine.
VALID_ACTION_TARGETS: dict[str, tuple[str, ...]] = {
    "reroute_power": ("power", "habitat", "comms", "lab", "greenhouse"),
    "ration_water": ("water", "greenhouse", "habitat"),
    "dispatch_rover": ("food", "rover", "greenhouse", "lab", "habitat", "water"),
    "repair_module": ("habitat", "oxygen", "water", "power", "comms"),
    "boost_oxygen": ("oxygen", "habitat"),
    "conserve_food": ("food", "habitat"),
}


class ColonySimulation:
    def __init__(self, ai: OllamaService, settings: Settings) -> None:
        self.ai = ai
        self.settings = settings
        self._lock = threading.RLock()
        self.store: ColonyStore | None = None
        if settings.persistence_enabled:
            try:
                self.store = ColonyStore(settings.db_path)
            except Exception:
                logger.exception(
                    "SQLite persistence could not be initialised; running in memory only."
                )

        self.elapsed_seconds = settings.simulation_start_seconds
        self.start_sol = settings.simulation_start_sol
        self.resources = Resources(water=78.4, oxygen=86.2, food=64.8, energy=72.6)
        self.habitat_integrity = 96.4
        self.morale = 88.1
        self.active_event: ActiveEvent | None = None
        self.agents: dict[AgentId, AgentProfile] = build_default_agents()
        self.ai_status = AIStatus(model=settings.ollama_model)
        # Optional single-agent runner installed by the orchestration layer. When
        # present, every operator message, event response and background brief is
        # executed through LangGraph instead of calling the model directly.
        self.agent_runner: Callable[[AgentId, str], AgentDecision] | None = None
        self.tick_count = 0
        self._event_seq = 0
        self._brief_queue: list[tuple[AgentId, str]] = []
        self._brief_signal = threading.Event()
        self._brief_worker: threading.Thread | None = None
        self.events: list[ColonyEvent] = [
            self._make_event("info", "Colony systems online", "All primary habitats reporting nominal."),
            self._make_event("info", "Sol 014 begun", "Dawn cycle complete. Solar array tracking the sun."),
        ]

        restored = False
        if self.store is not None:
            try:
                payload = self.store.load_state()
                if payload:
                    restored = self._restore_state(payload)
            except Exception:
                logger.exception("Could not restore the saved colony; starting a fresh one.")

        self.refresh_ai_status()
        if self.store is not None and not restored:
            self._save_state()
            for event in reversed(self.events):
                self._persist_event(event)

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

    def _append(self, event: ColonyEvent) -> None:
        self.events.insert(0, event)
        del self.events[30:]
        self._persist_event(event)

    # ------------------------------------------------------------ persistence
    def _persist_event(self, event: ColonyEvent) -> None:
        if self.store is None:
            return
        try:
            self.store.append_event(event)
        except Exception:
            logger.exception("Could not append colony event to SQLite.")

    def _serialize_state(self) -> dict[str, Any]:
        return {
            "version": 1,
            "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "elapsed_seconds": self.elapsed_seconds,
            "start_sol": self.start_sol,
            "tick_count": self.tick_count,
            "event_seq": self._event_seq,
            "resources": self.resources.model_dump(),
            "habitat_integrity": self.habitat_integrity,
            "morale": self.morale,
            "active_event": self.active_event.model_dump() if self.active_event else None,
            "agents": {
                aid: {
                    "status": "ONLINE" if agent.status == "BUSY" else agent.status,
                    "last_message": agent.last_message,
                    "last_reasoning": agent.last_reasoning,
                    "last_priority": agent.last_priority,
                    "last_action": agent.last_action,
                    "memory": list(agent.memory[-12:]),
                }
                for aid, agent in self.agents.items()
            },
            "events": [event.model_dump() for event in self.events],
        }

    def _save_state(self) -> None:
        if self.store is None:
            return
        try:
            self.store.save_state(self._serialize_state())
        except Exception:
            logger.exception("Could not persist colony state to SQLite.")

    def _restore_state(self, payload: dict[str, Any]) -> bool:
        """Validate a stored payload, then apply it atomically."""
        if payload.get("version") != 1:
            return False

        resources = Resources(**payload["resources"])
        active_event = ActiveEvent(**payload["active_event"]) if payload.get("active_event") else None
        events = [ColonyEvent(**item) for item in payload.get("events", [])][:30]
        elapsed_seconds = int(payload.get("elapsed_seconds", self.elapsed_seconds))
        start_sol = int(payload.get("start_sol", self.start_sol))
        tick_count = int(payload.get("tick_count", 0))
        event_seq = int(payload.get("event_seq", len(events)))
        habitat_integrity = _clamp(float(payload.get("habitat_integrity", self.habitat_integrity)))
        morale = _clamp(float(payload.get("morale", self.morale)))

        agent_updates: dict[str, dict[str, Any]] = {}
        for aid, saved in (payload.get("agents") or {}).items():
            if aid not in self.agents or not isinstance(saved, dict):
                continue
            status = saved.get("status")
            if status not in ("ONLINE", "FOCUSED", "ALERT"):
                status = "ONLINE"
            priority = saved.get("last_priority")
            if priority not in ("low", "medium", "high", "critical"):
                priority = "medium"
            agent_updates[aid] = {
                "status": status,
                "last_message": str(saved.get("last_message", ""))[:400],
                "last_reasoning": str(saved.get("last_reasoning", ""))[:300],
                "last_priority": priority,
                "last_action": str(saved.get("last_action", "none")),
                "memory": [str(item) for item in saved.get("memory", []) if item][-12:],
            }

        # Everything parsed successfully — commit to the live engine.
        self.elapsed_seconds = elapsed_seconds
        self.start_sol = start_sol
        self.tick_count = tick_count
        self._event_seq = event_seq
        self.resources = resources
        self.habitat_integrity = habitat_integrity
        self.morale = morale
        self.active_event = active_event
        self.events = events
        for aid, values in agent_updates.items():
            agent = self.agents[aid]
            for key, value in values.items():
                setattr(agent, key, value)
        return True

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

    def _action_guide(self, agent: AgentProfile) -> list[dict[str, Any]]:
        """Feasible actions for this agent, with preconditions resolved.

        The model sees what is actually possible right now instead of guessing;
        the engine still re-validates everything in ``apply_action``.
        """
        guide: list[dict[str, Any]] = []
        for action_type in agent.allowed_actions:
            targets = ACTION_GUIDE.get(action_type)
            if not targets:
                continue
            rows = []
            for target, (effect, needs_grid) in targets.items():
                emergency_power = action_type in {"reroute_power", "repair_module"} and target == "power"
                available = not needs_grid or emergency_power or self.resources.energy >= 4
                rows.append({"target": target, "effect": effect, "available": available})
            guide.append({"type": action_type, "targets": rows})
        return guide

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
        valid_targets = VALID_ACTION_TARGETS
        label = action.type.replace("_", " ").title()
        if action.type == "none":
            return "no physical action"

        if agent and action.type not in agent.allowed_actions:
            note = f"REJECTED {agent.name} unauthorized action {action.type}."
            self._append(self._make_event("system", "Action blocked", note, action.target))
            return note

        if action.type not in valid_targets or action.target not in valid_targets[action.type]:
            note = f"REJECTED unsafe {label} request (type={action.type}, target={action.target})."
            self._append(self._make_event("system", "Action blocked", note))
            return note

        intensity = _clamp(action.intensity)
        if intensity < 1:
            return f"{label} skipped (intensity below threshold)."

        # Preconditions: physical work draws from the grid. Emergency power
        # recovery is deliberately *not* gated, otherwise a drained colony can
        # never bootstrap itself out of a deadlock.
        emergency_power = action.type in {"reroute_power", "repair_module"} and action.target == "power"
        needs_grid = (
            action.type in {"repair_module", "dispatch_rover", "boost_oxygen"}
            or (action.type == "reroute_power" and action.target != "power")
        )
        if needs_grid and not emergency_power and self.resources.energy < 4:
            note = f"REJECTED {label}: insufficient grid energy."
            self._append(self._make_event("system", "Action blocked", note))
            return note

        r = self.resources
        if action.type == "reroute_power":
            if action.target == "power":
                # Shed non-essential loads back into the reserve. This is the
                # emergency bootstrap that works even on a flat battery.
                r.energy = _clamp(r.energy + intensity * 0.18)
                self.morale = _clamp(self.morale - intensity * 0.02)
                self.habitat_integrity = _clamp(self.habitat_integrity - intensity * 0.01)
            else:
                r.energy = _clamp(r.energy - intensity * 0.03)
                if action.target == "habitat":
                    self.habitat_integrity = _clamp(self.habitat_integrity + intensity * 0.06)
                elif action.target in ("comms", "lab", "greenhouse"):
                    self.morale = _clamp(self.morale + intensity * 0.02)
        elif action.type == "ration_water":
            r.water = _clamp(r.water + intensity * 0.03)
            self.morale = _clamp(self.morale - intensity * 0.008)
        elif action.type == "dispatch_rover":
            r.energy = _clamp(r.energy - intensity * 0.012)
            if action.target == "food":
                # Unload a recovered supply pod: food, water and power cells.
                r.food = _clamp(r.food + intensity * 0.07)
                r.water = _clamp(r.water + intensity * 0.03)
                r.energy = _clamp(r.energy + intensity * 0.03)
            elif action.target == "greenhouse":
                r.food = _clamp(r.food + intensity * 0.04)
            elif action.target == "water":
                r.water = _clamp(r.water + intensity * 0.03)
            elif action.target == "habitat":
                self.habitat_integrity = _clamp(self.habitat_integrity + intensity * 0.03)
            self.morale = _clamp(self.morale + intensity * 0.01)
        elif action.type == "repair_module":
            if action.target == "power":
                # Repairing the grid itself yields recoverable capacity.
                r.energy = _clamp(r.energy + intensity * 0.12)
                self.habitat_integrity = _clamp(self.habitat_integrity - intensity * 0.005)
            else:
                r.energy = _clamp(r.energy - intensity * 0.025)
                target_attribute = {
                    "habitat": "habitat_integrity",
                    "oxygen": "oxygen",
                    "water": "water",
                    "comms": "morale",
                }[action.target]
                current = getattr(self, target_attribute) if hasattr(self, target_attribute) else getattr(r, target_attribute)
                improved = _clamp(current + intensity * 0.09)
                if hasattr(self, target_attribute):
                    setattr(self, target_attribute, improved)
                else:
                    setattr(r, target_attribute, improved)
        elif action.type == "boost_oxygen":
            r.energy = _clamp(r.energy - intensity * 0.02)
            r.oxygen = _clamp(r.oxygen + intensity * 0.12)
        elif action.type == "conserve_food":
            r.food = _clamp(r.food + intensity * 0.03)
            self.morale = _clamp(self.morale - intensity * 0.008)

        note = f"{label} applied to {action.target} at {intensity:.0f}%"
        self._append(self._make_event("system", "Action executed", note, action.target))
        self._save_state()
        return note

    # --------------------------------------------------------------- AI bridge
    def build_agent_request(self, agent_id: AgentId, operator_message: str) -> dict[str, Any]:
        """Gather one agent's prompt context and mark it BUSY.

        Read-only with respect to colony state, so an orchestration graph may
        build several requests in parallel before any decision is applied.
        """
        with self._lock:
            agent = self._agent(agent_id)
            agent.status = "BUSY"
            telemetry = self._telemetry()
            telemetry["available_actions"] = self._action_guide(agent)
            # Do not feed the agent's own past decisions back as "activity":
            # small models treat those prose replies as current instructions and
            # repeat stale topics/numbers. Memory already carries the action note.
            relevant_events = [
                e.model_dump()
                for e in self.events[:6]
                if e.kind != "decision"
                and (e.facility in agent.focus_facilities or e.facility == "none" or e.kind == "system")
            ][:5]
            return {
                "system_prompt": agent.system_prompt(),
                "state": telemetry,
                "active_event": telemetry["active_event"],
                "recent_events": relevant_events,
                "memory": list(agent.memory[-6:]),
                "operator_message": operator_message,
            }

    def run_agent_inference(
        self, agent_id: AgentId, request: dict[str, Any]
    ) -> AgentDecision:
        """Call the LLM gateway for a prepared request without applying it.

        The returned decision is only a proposal. It must still pass
        ``commit_agent_decision`` (or orchestration validation first) before it
        can affect colony state.
        """
        try:
            decision = self.ai.generate_decision(**request)
        except OllamaError as exc:
            with self._lock:
                self._set_ai_error(exc)
                self.agents[agent_id].status = "ALERT" if self.active_event else "ONLINE"
                self._append(
                    self._make_event(
                        "system", "AI link failure", f"{self.agents[agent_id].name}: {exc}"
                    )
                )
                self._save_state()
            raise
        with self._lock:
            self.ai_status = AIStatus(
                available=True,
                model_available=True,
                model=self.settings.ollama_model,
                latency_ms=decision.latency_ms,
            )
        return decision

    def commit_agent_decision(self, agent_id: AgentId, decision: AgentDecision) -> str:
        """Validate and apply one generated decision through the engine."""
        with self._lock:
            return self._apply_decision(agent_id, decision)

    def ask_agent(self, agent_id: AgentId, operator_message: str) -> AgentDecision:
        """Generate and immediately apply one agent decision (legacy path)."""
        request = self.build_agent_request(agent_id, operator_message)
        decision = self.run_agent_inference(agent_id, request)
        self.commit_agent_decision(agent_id, decision)
        return decision

    def run_agent(self, agent_id: AgentId, operator_message: str) -> AgentDecision:
        """Run an agent through the orchestration graph when one is installed."""
        runner = self.agent_runner
        if runner is not None:
            return runner(agent_id, operator_message)
        return self.ask_agent(agent_id, operator_message)

    def note_system_event(self, title: str, detail: str, facility: str = "none") -> None:
        """Record an orchestration/validation event in the colony log."""
        with self._lock:
            self._append(self._make_event("system", title, detail[:300], facility))
            self._save_state()

    def note_validation_failure(self, agent_id: AgentId, detail: str) -> None:
        """Return a rejected agent to a safe status and record why it was blocked."""
        with self._lock:
            agent = self._agent(agent_id)
            agent.status = "ALERT" if self.active_event else "ONLINE"
            self._append(
                self._make_event("system", "Decision rejected", f"{agent.name}: {detail}"[:300])
            )
            self._save_state()

    def _apply_decision(self, agent_id: AgentId, decision: AgentDecision) -> str:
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
            self._make_event("decision", agent.name, f"{decision.message} [{note}]", decision.action.target)
        )
        if self.store is not None:
            try:
                self.store.append_decision(agent_id, decision, note, self.sol, self._clock())
            except Exception:
                logger.exception("Could not append agent decision to SQLite.")
        self._save_state()
        return note

    def _ask_aria(self, operator_message: str) -> AgentDecision:
        return self.run_agent("aria", operator_message)

    def _apply_effects(self, effects: dict[str, float]) -> None:
        for key, amount in effects.items():
            if key == "habitat":
                self.habitat_integrity = _clamp(self.habitat_integrity + amount)
            elif key == "morale":
                self.morale = _clamp(self.morale + amount)
            elif key in Resources.model_fields:
                setattr(self.resources, key, _clamp(getattr(self.resources, key) + amount))

    # ------------------------------------------------------------ public API
    def reset(self) -> SimulationSnapshot:
        """Restore the colony to its initial Sol 014 state and clear saved data."""
        with self._lock:
            self.elapsed_seconds = self.settings.simulation_start_seconds
            self.start_sol = self.settings.simulation_start_sol
            self.resources = Resources(water=78.4, oxygen=86.2, food=64.8, energy=72.6)
            self.habitat_integrity = 96.4
            self.morale = 88.1
            self.active_event = None
            self.agents = build_default_agents()
            self.tick_count = 0
            self._event_seq = 0
            self.events = []
            self._brief_queue.clear()
            if self.store is not None:
                try:
                    self.store.reset()
                except Exception:
                    logger.exception("Could not clear persisted colony state.")
            self._append(
                self._make_event("info", "Colony reset", "Command restored the colony to its initial state.")
            )
            self._save_state()
            return self.snapshot()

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
            # Baseline solar generation. Dust storms choke the array, but the
            # reserve always recovers a little, so the colony can never be
            # permanently stranded at zero power.
            solar = 0.9
            if self.active_event:
                if self.active_event.code == "dust_storm":
                    solar *= 0.15
                elif self.active_event.severity == "critical":
                    solar *= 0.55
            powered = r.energy >= 10
            r.oxygen = _clamp(r.oxygen - 0.32 * minutes * stress + (0.10 * minutes if powered else 0))
            r.water = _clamp(r.water - 0.26 * minutes * stress + (0.05 * minutes if powered else 0))
            r.food = _clamp(r.food - 0.13 * minutes * stress)
            r.energy = _clamp(r.energy + (solar - 0.22 * stress) * minutes)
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
            self._save_state()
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
                    self.run_agent(agent_id, message)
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
            self._make_event(
                definition["severity"],
                definition["title"],
                definition["detail"],
                definition["facility"],
            )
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
                self._append(self._make_event("info", "Event cleared", "Colony returned to nominal operations."))
                self._save_state()
                return self.snapshot()
            definition = self._trigger_event_locked(kind)
            if not definition:
                raise ValueError(f"Unknown event: {kind}")
            owner = self._event_owner(definition["facility"])
            message = f"Emergency briefing: {definition['brief']}"
            self._save_state()
        self.run_agent(owner, message)
        return self.snapshot()

    def send_message(self, agent_id: AgentId, text: str) -> AgentDecision:
        text = text.strip()
        if not text:
            raise ValueError("Message cannot be empty.")
        with self._lock:
            agent = self._agent(agent_id)
            self._append(self._make_event("info", f"Command → {agent.name}", text[:240], agent.facility))
        return self.run_agent(agent_id, f"Operator says: {text}")
