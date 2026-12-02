"""AETHER FastAPI application.

The browser only ever calls these endpoints. Ollama connection details stay in
the Python process and are never returned except as a human-readable status.
"""

from __future__ import annotations

import asyncio

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .models import AdvanceRequest, ChatRequest, ChatResponse, EventRequest, MessageResponse
from .services import OllamaError, OllamaService
from .simulation.engine import ColonySimulation

settings = get_settings()
ollama = OllamaService(settings)
engine = ColonySimulation(ollama, settings)

app = FastAPI(
    title="AETHER Colony Command API",
    version="1.0.0",
    description="Local-first Mars colony simulation with an Ollama-backed AI commander.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(OllamaError)
async def handle_ollama_error(_request: Request, exc: OllamaError) -> JSONResponse:
    """Surface a clear, non-secret error to the UI without mocking a reply."""
    return JSONResponse(
        status_code=503,
        content={
            "detail": str(exc),
            "snapshot": engine.snapshot().model_dump(mode="json"),
        },
    )


@app.get("/")
def root() -> dict[str, str]:
    return {"system": "AETHER", "api": "/api", "status": "online"}


@app.get("/health")
def probe() -> dict[str, str]:
    """Lightweight liveness endpoint used by process supervisors."""
    return {"status": "ok"}


@app.get("/api/health")
async def health() -> dict:
    status = await asyncio.to_thread(ollama.health)
    return {
        "api": "online",
        "model": status.model,
        "ollama_available": status.available,
        "model_available": status.model_available,
        "error": status.error,
    }


@app.get("/api/state")
async def get_state() -> dict:
    return (await asyncio.to_thread(engine.snapshot)).model_dump(mode="json")


@app.post("/api/simulation/advance")
async def advance(request: AdvanceRequest) -> dict:
    # Emergency briefs are handled by the engine's background worker, so a slow
    # local model never blocks the simulation clock or the UI.
    snapshot = await asyncio.to_thread(engine.advance, request.seconds)
    return {"snapshot": snapshot.model_dump(mode="json"), "decision": None}


@app.post("/api/simulation/reset")
async def reset_simulation() -> dict:
    snapshot = await asyncio.to_thread(engine.reset)
    return {
        "ok": True,
        "detail": "Colony reset to its initial state.",
        "snapshot": snapshot.model_dump(mode="json"),
    }


@app.get("/api/persistence")
async def persistence_status() -> dict:
    if engine.store is None:
        return {"enabled": False}
    stats = await asyncio.to_thread(engine.store.stats)
    return {"enabled": True, **stats}


@app.post("/api/simulation/event")
async def trigger_event(request: EventRequest) -> dict:
    snapshot = await asyncio.to_thread(engine.trigger_event, request.kind)
    return {"ok": True, "detail": f"Event {request.kind} processed.", "snapshot": snapshot.model_dump(mode="json")}


@app.post("/api/agents/message")
async def send_agent_message(request: ChatRequest) -> ChatResponse:
    decision = await asyncio.to_thread(engine.send_message, request.agent_id, request.message)
    return ChatResponse(
        agent_id=request.agent_id,
        decision=decision,
        snapshot=await asyncio.to_thread(engine.snapshot),
    )


@app.post("/api/aria/message")
async def send_aria_message(request: ChatRequest) -> ChatResponse:
    # Compatibility alias for the original Aria-only endpoint.
    decision = await asyncio.to_thread(engine.send_message, "aria", request.message)
    return ChatResponse(
        agent_id="aria",
        decision=decision,
        snapshot=await asyncio.to_thread(engine.snapshot),
    )
