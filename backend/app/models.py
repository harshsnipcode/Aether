"""Pydantic schemas shared by the API, the simulation engine and the AI service."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


ResourceKey = Literal["water", "oxygen", "food", "energy"]
FacilityKey = Literal[
    "power", "water", "oxygen", "food", "habitat", "comms", "lab", "greenhouse", "rover", "none"
]
ActionType = Literal[
    "none",
    "reroute_power",
    "ration_water",
    "dispatch_rover",
    "repair_module",
    "boost_oxygen",
    "conserve_food",
]
Severity = Literal["info", "warning", "critical"]
ColonyStatus = Literal["NOMINAL", "CAUTION", "CRITICAL"]
AgentId = Literal["aria", "marcus", "elena", "david", "nova"]


class Resources(BaseModel):
    water: float = Field(ge=0, le=100)
    oxygen: float = Field(ge=0, le=100)
    food: float = Field(ge=0, le=100)
    energy: float = Field(ge=0, le=100)


class ActiveEvent(BaseModel):
    code: str
    title: str
    detail: str
    severity: Severity
    facility: FacilityKey = "none"
    started_at: str


class ColonyEvent(BaseModel):
    id: str
    sol: int
    clock: str
    kind: Literal["info", "warning", "critical", "decision", "system"]
    title: str
    detail: str
    facility: FacilityKey = "none"


class AgentAction(BaseModel):
    """A *request* for a physical change. Never executed directly by the AI service.

    The simulation engine validates type, target, intensity and preconditions before
    anything is applied to colony state.
    """

    type: ActionType = "none"
    target: FacilityKey = "none"
    intensity: float = Field(default=0, ge=0, le=100)
    reason: str = Field(default="", max_length=300)


class AgentDecision(BaseModel):
    message: str = Field(default="", max_length=1200)
    reasoning: str = Field(default="", max_length=600)
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    action: AgentAction = Field(default_factory=AgentAction)
    created_at: str
    latency_ms: int | None = None


class AgentStatus(BaseModel):
    id: AgentId
    name: str
    role: str
    area: str
    facility: FacilityKey = "none"
    status: Literal["ONLINE", "FOCUSED", "ALERT", "BUSY"] = "ONLINE"
    last_message: str = "Awaiting first directive from command."
    last_reasoning: str = ""
    last_priority: Literal["low", "medium", "high", "critical"] = "medium"
    last_action: str = "none"
    memory_summary: list[str] = Field(default_factory=list)


class AriaStatus(AgentStatus):
    id: AgentId = "aria"
    name: str = "Commander Aria"
    role: str = "Colony Commander"
    area: str = "Command Habitat"
    facility: FacilityKey = "habitat"
    last_decision: str = "Awaiting first directive from command."


class AIStatus(BaseModel):
    available: bool = False
    model_available: bool = False
    model: str = "qwen3.5:4b"
    error: str | None = None
    latency_ms: int | None = None


class SimulationSnapshot(BaseModel):
    sol: int
    clock: str
    elapsed_seconds: int
    status: ColonyStatus
    resources: Resources
    habitat_integrity: float
    morale: float
    active_event: ActiveEvent | None = None
    events: list[ColonyEvent]
    agents: list[AgentStatus]
    aria: AriaStatus
    ai: AIStatus


class ChatRequest(BaseModel):
    agent_id: AgentId = "aria"
    message: str = Field(min_length=1, max_length=1500)


class AdvanceRequest(BaseModel):
    seconds: int = Field(default=60, ge=1, le=3600)


class EventRequest(BaseModel):
    kind: Literal[
        "dust_storm",
        "oxygen_leak",
        "power_surge",
        "water_contamination",
        "comms_blackout",
        "supply_drop",
        "clear",
    ]


class OrchestrateRequest(BaseModel):
    """Aria-coordinated multi-agent cycle (additive endpoint)."""

    message: str = Field(default="", max_length=1500)
    focus: AgentId | None = None
    max_participants: int | None = Field(default=None, ge=1, le=5)


class ChatResponse(BaseModel):
    agent_id: AgentId
    decision: AgentDecision
    snapshot: SimulationSnapshot


class MessageResponse(BaseModel):
    ok: bool
    detail: str
    snapshot: SimulationSnapshot
