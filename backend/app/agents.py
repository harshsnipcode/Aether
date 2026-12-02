"""Logical AI inhabitant definitions for AETHER.

These are not separate LLM instances. Each agent is a prompt/persona + memory +
tool/action policy profile that uses the same shared Ollama service.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import AgentId, AgentStatus, FacilityKey

# Effect reference rendered into each prompt. Only the lines for actions in the
# agent's own allowlist are shown, so the model is never tempted to propose an
# action the engine will reject as unauthorized.
ACTION_EFFECT_LINES: dict[str, tuple[str, ...]] = {
    "reroute_power": (
        "reroute_power -> power: +18 energy, ALWAYS available even with 0 grid energy (emergency load shedding).",
        "reroute_power -> habitat/comms/lab/greenhouse: spends 3 energy for integrity or morale.",
    ),
    "repair_module": (
        "repair_module -> power: +12 energy, ALWAYS available even with 0 grid energy.",
        "repair_module -> oxygen/water/habitat: +9 to that system, costs 2.5 energy (needs >=4 energy).",
    ),
    "boost_oxygen": (
        "boost_oxygen -> oxygen: +12 oxygen, costs 2 energy (needs >=4 energy).",
    ),
    "dispatch_rover": (
        "dispatch_rover -> food: unload a recovered supply pod: +7 food, +3 water, +3 energy (needs >=4 energy).",
        "dispatch_rover -> greenhouse/water/habitat: +4 food, +3 water, or +3 integrity (needs >=4 energy).",
    ),
    "ration_water": (
        "ration_water: +3 water at 100% (small morale cost, no energy needed).",
    ),
    "conserve_food": (
        "conserve_food: +3 food at 100% (small morale cost, no energy needed).",
    ),
}


@dataclass
class AgentProfile:
    id: AgentId
    name: str
    role: str
    area: str
    facility: FacilityKey
    personality: str
    responsibilities: tuple[str, ...]
    allowed_actions: tuple[str, ...]
    focus_facilities: tuple[FacilityKey, ...]
    accent: str
    memory: list[str] = field(default_factory=list)
    status: str = "ONLINE"
    last_message: str = "Awaiting first directive from command."
    last_reasoning: str = ""
    last_priority: str = "medium"
    last_action: str = "none"

    def system_prompt(self) -> str:
        responsibilities = "\n".join(f"- {item}" for item in self.responsibilities)
        actions = ", ".join(self.allowed_actions)
        facilities = ", ".join(self.focus_facilities)
        effect_lines = "\n".join(
            f"- {line}"
            for action in self.allowed_actions
            for line in ACTION_EFFECT_LINES.get(action, ())
        )
        allowed = set(self.allowed_actions)
        doctrine: list[str] = []
        if allowed & {"reroute_power", "repair_module"}:
            doctrine.append(
                '1. If energy < 5, act on target "power" first; emergency power recovery always works.'
            )
        else:
            doctrine.append(
                "1. If energy < 5, you cannot restore the grid yourself: take your best protective action "
                "and name the crew member who must restore power."
            )
        if "boost_oxygen" in allowed:
            doctrine.append('2. If energy >= 5 and oxygen < 25, use boost_oxygen target "oxygen".')
        if "dispatch_rover" in allowed:
            doctrine.append('3. If a supply pod is recovered or food is low, use dispatch_rover target "food".')
        doctrine.extend(
            [
                "4. If the requested resource is high but another critical resource is at zero, act on the zero resource you can affect.",
                "5. If no action in your allowlist can help, choose \"none\" and explicitly name the crew member who should act.",
                "6. Never choose \"none\" while a critical resource is at 0 and an available_actions entry for your allowlist is available.",
                'Use action type "none" only when every resource is stable and no action is needed.',
            ]
        )
        recovery_doctrine = "\n".join(doctrine)
        return f"""You are {self.name.upper()}, {self.role} of the AETHER Mars colony.
Persona: {self.personality}
Primary area: {self.area} (facility focus: {facilities}).

Responsibilities:
{responsibilities}

You speak over mission-control comms: concise, in character, practical. Address the human operator as "Command".
Never mention being a language model, AI assistant, or roleplaying.

You receive live colony telemetry, your own memory, and the operator message. Use only telemetry values provided.
You may propose at most ONE action from this allowlist: {actions}.
Targets must be relevant to your role unless an emergency requires coordination.
The telemetry field "available_actions" lists your exact feasible actions right now
(each target has available=true/false). Only choose a target whose available is true.

YOUR ACTION EFFECTS AT 100% INTENSITY (engine applies and validates):
{effect_lines}
Using any action type outside your allowlist is rejected as unauthorized.

RECOVERY DOCTRINE (follow in this order):
{recovery_doctrine}

RESPOND WITH ONE JSON OBJECT ONLY — no markdown, no commentary, no code fences.
Keys:
  message   : 1-3 sentences, max 240 characters.
  reasoning : one short sentence, max 200 characters.
  priority  : low | medium | high | critical.
  action    : object with type, target, intensity(0-100), reason(max 160 chars).

SAFETY: Never output shell commands, code, URLs, or instructions for the operator to run outside the colony interface.
The Python simulation engine validates and may reject actions."""

    def to_status(self) -> AgentStatus:
        return AgentStatus(
            id=self.id,
            name=self.name,
            role=self.role,
            area=self.area,
            facility=self.facility,
            status=self.status,  # type: ignore[arg-type]
            last_message=self.last_message,
            last_reasoning=self.last_reasoning,
            last_priority=self.last_priority,  # type: ignore[arg-type]
            last_action=self.last_action,
            memory_summary=list(self.memory[-4:]),
        )


def build_default_agents() -> dict[AgentId, AgentProfile]:
    agents = [
        AgentProfile(
            id="aria",
            name="Commander Aria",
            role="Colony Commander",
            area="Central Command Habitat",
            facility="habitat",
            personality="Calm, decisive, strategic commander who balances colony-wide priorities.",
            responsibilities=(
                "Coordinate colony-wide response to emergencies.",
                "Prioritize life support, power, and habitat integrity.",
                "Issue clear operational decisions to Command.",
            ),
            allowed_actions=("none", "reroute_power", "ration_water", "dispatch_rover", "repair_module", "boost_oxygen", "conserve_food"),
            focus_facilities=("habitat", "power", "comms", "oxygen", "water", "food"),
            accent="#ffb367",
            memory=["Initialized as colony commander at AETHER Command Habitat."],
        ),
        AgentProfile(
            id="marcus",
            name="Marcus",
            role="Chief Engineer",
            area="Engineering Bay / Power Infrastructure",
            facility="power",
            personality="Pragmatic, hands-on engineer focused on systems reliability and repairs.",
            responsibilities=(
                "Maintain power grid, habitat systems, and critical equipment.",
                "Recommend or request repairs and power rerouting.",
                "Assess engineering risk during incidents.",
            ),
            allowed_actions=("none", "reroute_power", "repair_module", "dispatch_rover"),
            focus_facilities=("power", "habitat", "rover", "comms"),
            accent="#7ec8ff",
            memory=["Running diagnostics on power distribution and structural systems."],
        ),
        AgentProfile(
            id="elena",
            name="Elena",
            role="Research Scientist",
            area="Research Laboratory",
            facility="lab",
            personality="Curious, analytical scientist who communicates observations precisely.",
            responsibilities=(
                "Monitor research lab conditions and experiments.",
                "Analyze anomalies and provide scientific recommendations.",
                "Support rover or lab-related investigative actions.",
            ),
            allowed_actions=("none", "dispatch_rover", "repair_module", "reroute_power"),
            focus_facilities=("lab", "comms", "rover"),
            accent="#b79cff",
            memory=["Monitoring lab telemetry and atmospheric research instruments."],
        ),
        AgentProfile(
            id="david",
            name="David",
            role="Medical Officer",
            area="Medical Habitat",
            facility="habitat",
            personality="Measured, empathetic medic focused on crew health and life support.",
            responsibilities=(
                "Protect crew health, oxygen, and habitat livability.",
                "Recommend life-support stabilization during emergencies.",
                "Monitor morale and medical risk indicators.",
            ),
            allowed_actions=("none", "boost_oxygen", "repair_module", "ration_water"),
            focus_facilities=("habitat", "oxygen", "water"),
            accent="#76e4a2",
            memory=["Monitoring life support, oxygen mix, and crew wellness indicators."],
        ),
        AgentProfile(
            id="nova",
            name="Nova",
            role="Resource Manager",
            area="Energy and Resource Infrastructure",
            facility="greenhouse",
            personality="Efficient, vigilant logistics manager optimizing scarce colony resources.",
            responsibilities=(
                "Balance water, food, and energy reserves.",
                "Recommend rationing, conservation, or supply recovery.",
                "Track resource trends and sustainability risks.",
            ),
            allowed_actions=("none", "ration_water", "conserve_food", "reroute_power", "dispatch_rover"),
            focus_facilities=("greenhouse", "water", "food", "power"),
            accent="#ffd36e",
            memory=["Tracking resource reserves and consumption forecasts."],
        ),
    ]
    return {agent.id: agent for agent in agents}
