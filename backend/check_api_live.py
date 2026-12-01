"""End-to-end check of the running FastAPI server, including a real Ollama call.

Start the server first:  python -m uvicorn app.main:app --port 8000
Then run:               python check_api_live.py
"""

from __future__ import annotations

import json

import requests

BASE = "http://127.0.0.1:8000"


def show(label: str, payload) -> None:
    print(f"\n--- {label} ---")
    print(json.dumps(payload, indent=2, ensure_ascii=False)[:2200])


def main() -> int:
    try:
        health = requests.get(f"{BASE}/api/health", timeout=10).json()
    except requests.RequestException as exc:
        print(f"FAIL: backend is not running at {BASE}: {exc}")
        return 1
    show("health", health)
    if not health.get("ollama_available") or not health.get("model_available"):
        print("FAIL: local Ollama/model not available.")
        return 1

    state = requests.get(f"{BASE}/api/state", timeout=10).json()
    show("state summary", {k: state[k] for k in ("sol", "clock", "status", "resources", "aria", "ai")})

    response = requests.post(
        f"{BASE}/api/simulation/event",
        json={"kind": "dust_storm"},
        timeout=240,
    )
    if response.status_code != 200:
        show("event failure", response.json())
        return 1
    event_result = response.json()
    show("event + Aria decision", {
        "active_event": event_result["snapshot"]["active_event"],
        "aria": event_result["snapshot"]["aria"],
        "ai": event_result["snapshot"]["ai"],
    })

    response = requests.post(
        f"{BASE}/api/aria/message",
        json={"message": "Aria, confirm your plan and report the current priority."},
        timeout=240,
    )
    if response.status_code != 200:
        show("message failure", response.json())
        return 1
    show("command message", response.json()["decision"])

    response = requests.post(f"{BASE}/api/simulation/advance", json={"seconds": 60}, timeout=240)
    show("advance", {"status": response.status_code, "clock": response.json().get("snapshot", {}).get("clock")})
    print("\nPASS — backend + live Ollama integration verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
