"""Real integration check against the configured LLM gateway.

Usage (from the backend folder):
    python verify_ollama.py

This performs an actual non-streaming request to the LiteLLM
``/v1/chat/completions`` endpoint using the configured model alias. It does not
download anything and does not mock the response. The filename is kept for
backward compatibility with earlier docs.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.config import get_settings
from app.services import OllamaError, OllamaService


def main() -> int:
    settings = get_settings()
    service = OllamaService(settings)
    print(f"Gateway URL: {settings.llm_gateway_url}")
    print(f"Model      : {settings.llm_model}")

    status = service.health()
    print(f"Reachable  : {status.available}")
    print(f"Installed  : {status.model_available}")
    if status.error:
        print(f"Health note: {status.error}")
    if not status.available or not status.model_available:
        print("FAIL: The LLM gateway is not ready. Start LiteLLM/Ollama and install the configured model.")
        return 1

    try:
        decision = service.generate_decision(
            state={
                "sol": 14,
                "clock": "06:42",
                "status": "CAUTION",
                "resources": {"water": 71.2, "oxygen": 63.8, "food": 58.4, "energy": 41.6},
                "habitat_integrity": 92.0,
                "morale": 81.0,
                "active_event": {
                    "code": "dust_storm",
                    "title": "Dust front inbound",
                    "severity": "warning",
                    "facility": "power",
                },
            },
            active_event={
                "code": "dust_storm",
                "title": "Dust front inbound",
                "detail": "Solar yield is falling.",
                "severity": "warning",
                "facility": "power",
            },
            recent_events=[{"clock": "06:38", "title": "Array output down 18%", "detail": "Dust accumulation."}],
            operator_message="Aria, give me a status report and protect the power reserve.",
        )
    except OllamaError as exc:
        print(f"FAIL: {exc}")
        return 1

    print("\nPASS — live model response:")
    print(json.dumps(decision.model_dump(mode="json"), indent=2, ensure_ascii=False))
    print(f"\nLatency: {decision.latency_ms} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
