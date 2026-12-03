"""Aria's deterministic coordination policy.

Aria is the graph's central coordinator: she inspects a colony snapshot,
identifies the highest-risk problems, chooses which crew members to involve,
and writes a directive for each. The planning step itself does not call the
model, so routing is fast, predictable and testable; the selected agents are
the only ones that perform inference.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..models import SimulationSnapshot
from .state import AGENT_ORDER

# Facility -> crew member accountable for it. Mirrors the engine's event owner
# mapping without importing a private helper.
FACILITY_OWNER: dict[str, str] = {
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

DISPLAY_NAMES = {
    "aria": "Commander Aria",
    "marcus": "Marcus",
    "elena": "Elena",
    "david": "David",
    "nova": "Nova",
}


@dataclass
class CoordinationPlan:
    participants: list[str]
    directives: dict[str, str]
    problems: list[str]
    reason: str
    colony: dict[str, Any] = field(default_factory=dict)


def _risk(problems: list[str], owner: str, detail: str) -> None:
    problems.append(f"{detail} -> {DISPLAY_NAMES.get(owner, owner)}")


def assess_colony(
    snapshot: SimulationSnapshot,
    *,
    mode: str,
    requested_agent: str | None = None,
    focus: str | None = None,
    operator_message: str = "",
    max_participants: int = 3,
) -> CoordinationPlan:
    """Inspect the snapshot and decide who should act."""
    r = snapshot.resources
    problems: list[str] = []
    owners: list[str] = []

    def add(owner: str, detail: str) -> None:
        _risk(problems, owner, detail)
        if owner not in owners:
            owners.append(owner)

    if snapshot.active_event is not None:
        event = snapshot.active_event
        owner = FACILITY_OWNER.get(event.facility, "aria")
        add(owner, f"{event.severity.upper()} event {event.code}: {event.title}")

    if r.energy < 15:
        add("marcus", f"Power reserve critical at {r.energy:.1f}%")
    if r.oxygen < 25:
        add("david", f"Oxygen at {r.oxygen:.1f}%")
    if r.water < 20:
        add("nova", f"Water at {r.water:.1f}%")
    if r.food < 20:
        add("nova", f"Food at {r.food:.1f}%")
    if snapshot.habitat_integrity < 75:
        add("david", f"Habitat integrity at {snapshot.habitat_integrity:.1f}%")
    if r.energy < 10:
        add("elena", f"Power-starved lab/comms at {r.energy:.1f}% energy")

    # A direct operator message or an event brief must answer as the addressed
    # crew member: the API returns that agent's decision.
    if mode in {"direct", "event", "brief"} or requested_agent:
        agent = requested_agent or focus or "aria"
        if agent not in AGENT_ORDER:
            agent = "aria"
        return CoordinationPlan(
            participants=[agent],
            directives={agent: operator_message},
            problems=problems,
            reason=(
                f"Aria inspected the colony ({len(problems)} risk signal(s)) and routed "
                f"the request to {DISPLAY_NAMES.get(agent, agent)}."
            ),
            colony=snapshot.model_dump(mode="json"),
        )

    # Coordination cycle: Aria picks the owners of the most pressing problems.
    selected: list[str] = []
    if focus:
        selected = [focus]
    else:
        selected = owners[: max(0, max_participants)]
    if not selected:
        selected = ["aria"]

    directives: dict[str, str] = {}
    for agent in selected:
        if agent == "aria":
            directive = (
                "Aria coordination cycle. The colony is stable. Summarize the current "
                "readiness and name one preventive priority for the crew."
            )
        else:
            relevant = [
                p for p in problems if p.endswith(DISPLAY_NAMES.get(agent, agent))
            ]
            detail = "; ".join(relevant) if relevant else "Provide a status assessment."
            directive = (
                f"Aria coordination cycle. {detail}. Propose exactly one concrete action "
                "from your authorized action list, with a bounded intensity, or use "
                'action.type "none" if no safe action is available.'
            )
            if operator_message:
                directive = f"{directive} Commander note: {operator_message}"
        directives[agent] = directive

    return CoordinationPlan(
        participants=selected,
        directives=directives,
        problems=problems,
        reason=(
            "Aria selected "
            + ", ".join(DISPLAY_NAMES.get(a, a) for a in selected)
            + f" from {len(problems)} risk signal(s), keeping inference parallel and "
            "state commits serialized."
        ),
        colony=snapshot.model_dump(mode="json"),
    )
