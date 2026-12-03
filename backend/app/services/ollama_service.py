"""Shared LiteLLM-backed inference service for all AETHER agents.

This is the *only* module that talks to the AI gateway. Agents provide their own
system prompt, memory, and role context; this service handles the shared model
request, parsing, and error normalization. It never changes colony state.

The class and exception names are retained for compatibility with the existing
simulation engine and helper scripts. The gateway speaks the OpenAI-compatible
``/v1/chat/completions`` API; LiteLLM translates that to Ollama on the host.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any

import requests

from ..config import Settings
from ..models import AIStatus, AgentAction, AgentDecision


class OllamaError(Exception):
    """Base class for AI link failures."""


class OllamaUnavailableError(OllamaError):
    """The LLM gateway is unreachable, timed out, or rejected the request."""


class OllamaModelNotFoundError(OllamaError):
    """The configured model alias is not exposed by the LLM gateway."""


class OllamaResponseError(OllamaError):
    """The gateway answered, but the response could not be parsed into a decision."""


ALLOWED_ACTION_TYPES = (
    "none",
    "reroute_power",
    "ration_water",
    "dispatch_rover",
    "repair_module",
    "boost_oxygen",
    "conserve_food",
)
ALLOWED_TARGETS = (
    "none",
    "power",
    "water",
    "oxygen",
    "food",
    "habitat",
    "comms",
    "lab",
    "greenhouse",
    "rover",
)

# Structured output schema.  "no action" is represented by action.type == "none"
# to stay compatible with Ollama's constrained JSON decoder.
DECISION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "reasoning": {"type": "string"},
        "priority": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
        "action": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": list(ALLOWED_ACTION_TYPES)},
                "target": {"type": "string", "enum": list(ALLOWED_TARGETS)},
                "intensity": {"type": "number", "minimum": 0, "maximum": 100},
                "reason": {"type": "string"},
            },
            "required": ["type", "target", "intensity", "reason"],
        },
    },
    "required": ["message", "reasoning", "priority", "action"],
}


DEFAULT_SYSTEM_PROMPT = """You are an AETHER colony AI inhabitant.
Respond with one JSON object containing message, reasoning, priority, and action."""


class OllamaService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})
        if settings.llm_api_key:
            self._session.headers.update(
                {"Authorization": f"Bearer {settings.llm_api_key}"}
            )
        # Single shared local model: serialize requests to avoid concurrent Qwen runs.
        self._infer_lock = threading.Lock()

    # ------------------------------------------------------------------ helpers
    def _url(self, path: str) -> str:
        return f"{self.settings.llm_gateway_url.rstrip('/')}{path}"

    @staticmethod
    def _friendly_connection_error(exc: requests.RequestException, url: str) -> str:
        if isinstance(exc, requests.Timeout):
            return (
                f"LLM gateway at {url} did not respond in time. "
                "Check that the LiteLLM container and Ollama are running."
            )
        if isinstance(exc, requests.ConnectionError):
            return (
                f"LLM gateway is not reachable at {url}. "
                "Check that the LiteLLM container is running and healthy."
            )
        if isinstance(exc, requests.HTTPError):
            code = exc.response.status_code if exc.response is not None else "?"
            if code in (401, 403):
                return (
                    f"LiteLLM rejected the gateway API key (HTTP {code}). "
                    "Check LITELLM_MASTER_KEY and AETHER_LLM_API_KEY."
                )
            return f"LLM gateway returned HTTP {code}: {exc}"
        return f"LLM gateway request failed: {exc}"

    @staticmethod
    def _response_detail(response: requests.Response) -> str:
        """Extract a readable provider/gateway error without leaking secrets."""
        try:
            payload = response.json()
        except ValueError:
            return response.text[:300]
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                return str(
                    error.get("message")
                    or error.get("detail")
                    or error.get("code")
                    or error
                )[:500]
            if error:
                return str(error)[:500]
            return str(payload.get("detail") or payload.get("message") or "")[:500]
        return str(payload)[:300]

    # ------------------------------------------------------------------- health
    def health(self) -> AIStatus:
        """Check gateway reachability and whether the model alias is exposed."""
        status = AIStatus(model=self.settings.llm_model)
        try:
            response = self._session.get(
                self._url("/v1/models"), timeout=self.settings.llm_health_timeout
            )
            response.raise_for_status()
            payload = response.json()
            models = payload.get("data", payload.get("models", []))
        except (requests.RequestException, ValueError) as exc:
            status.error = (
                self._friendly_connection_error(exc, self.settings.llm_gateway_url)
                if isinstance(exc, requests.RequestException)
                else "LiteLLM returned an invalid response."
            )
            return status

        status.available = True
        names = [str(item.get("id") or item.get("name") or "") for item in models]
        configured = self.settings.llm_model
        status.model_available = configured in names or any(
            name.split(":")[0] == configured.split(":")[0] for name in names
        )
        if not status.model_available:
            status.error = (
                f"Model alias '{configured}' is not exposed by LiteLLM. "
                "Check infra/litellm/config.yaml and restart the gateway."
            )
        return status

    def ensure_model(self) -> None:
        """Raise a clear error if the gateway or model alias is missing."""
        status = self.health()
        if not status.available:
            raise OllamaUnavailableError(status.error or "LiteLLM is unavailable.")
        if not status.model_available:
            raise OllamaModelNotFoundError(status.error or "Model is unavailable.")

    # ------------------------------------------------------------------ payload
    @staticmethod
    def _compact_memory(memory: list[str]) -> str:
        """Render memory as short action notes instead of full past replies.

        Stored memory contains the agent's complete previous message. Feeding
        those replies back verbatim makes small models repeat stale sentences
        and numbers (for example an old oxygen reading). Keep the timestamp and
        recorded action note so memory stays useful without becoming a script.
        """
        lines: list[str] = []
        for item in memory[-6:]:
            text = str(item).strip()
            match = re.match(r"^\[([^\]]+)\]\s*(.*)$", text)
            clock, rest = (match.group(1), match.group(2)) if match else ("--:--", text)
            note_match = re.search(r"\(([^()]*)\)\s*$", rest)
            if note_match:
                note = note_match.group(1).strip() or "none"
                if note.lower().startswith("no physical action"):
                    note = "no action taken"
                lines.append(f"- [{clock}] previous action: {note}")
            elif rest:
                lines.append(f"- [{clock}] previous note: {rest[:100]}")
        return "\n".join(lines) or "- No prior memory."

    def _build_payload(
        self,
        *,
        system_prompt: str,
        state: dict[str, Any],
        active_event: dict[str, Any] | None,
        recent_events: list[dict[str, Any]],
        memory: list[str],
        operator_message: str,
    ) -> dict[str, Any]:
        telemetry = json.dumps(state, ensure_ascii=False, indent=2)
        event_text = json.dumps(active_event, ensure_ascii=False) if active_event else "None — colony is stable."
        log_text = "\n".join(
            f"- [{e.get('clock', '--:--')}] {e.get('title', '')}: {e.get('detail', '')}"
            for e in recent_events
            or [{"clock": "--:--", "title": "No recent activity", "detail": ""}]
        )
        memory_text = self._compact_memory(memory)
        user_content = (
            "OPERATOR MESSAGE (answer this message directly):\n"
            f"{operator_message}\n\n"
            "RULES FOR THIS REPLY:\n"
            "- Address the operator's current message. Do not change the subject.\n"
            "- Only discuss resources or facilities related to the operator's message, "
            "unless LIVE COLONY TELEMETRY shows an active critical emergency.\n"
            "- YOUR MEMORY is a historical log of your past replies. It may be stale "
            "or wrong. Do not repeat or paraphrase it, and never quote numbers from it.\n"
            "- Use only LIVE COLONY TELEMETRY for current values.\n"
            "- If no physical action is needed, use action.type \"none\" and target \"none\".\n\n"
            "LIVE COLONY TELEMETRY (authoritative — do not change these numbers):\n"
            f"{telemetry}\n\n"
            f"CURRENT EVENT / EMERGENCY:\n{event_text}\n\n"
            f"RELEVANT ACTIVITY LOG:\n{log_text}\n\n"
            f"YOUR MEMORY (historical only — may be stale):\n{memory_text}\n\n"
            "Respond with the JSON object described in your instructions."
        )
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt or DEFAULT_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.25,
            "max_tokens": 400,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "aether_decision",
                    "schema": DECISION_SCHEMA,
                    "strict": True,
                },
            },
        }
        return payload

    @staticmethod
    def _parse_content(content: str) -> dict[str, Any]:
        text = (content or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text).strip()
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise OllamaResponseError("Model response did not contain a JSON object.")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise OllamaResponseError(f"Model response was not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise OllamaResponseError("Model response was not a JSON object.")
        return data

    @staticmethod
    def _coerce_action(raw: Any) -> AgentAction:
        data = raw if isinstance(raw, dict) else {}
        action_type = data.get("type", "none")
        if action_type not in ALLOWED_ACTION_TYPES:
            action_type = "none"
        target = data.get("target", "none")
        if target not in ALLOWED_TARGETS:
            target = "none"
        try:
            intensity = float(data.get("intensity", 0))
        except (TypeError, ValueError):
            intensity = 0.0
        intensity = max(0.0, min(100.0, intensity))
        return AgentAction(
            type=action_type,  # type: ignore[arg-type]
            target=target,  # type: ignore[arg-type]
            intensity=intensity,
            reason=str(data.get("reason", ""))[:300],
        )

    # --------------------------------------------------------------- generation
    def generate_decision(
        self,
        *,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        state: dict[str, Any],
        active_event: dict[str, Any] | None,
        recent_events: list[dict[str, Any]],
        memory: list[str] | None = None,
        operator_message: str,
    ) -> AgentDecision:
        """Send one non-streaming chat request and return a validated decision.

        Raises OllamaUnavailableError / OllamaModelNotFoundError /
        OllamaResponseError. No fallback or mock text is ever produced here.
        """
        started = time.perf_counter()
        payload = self._build_payload(
            system_prompt=system_prompt,
            state=state,
            active_event=active_event,
            recent_events=recent_events,
            memory=memory or [],
            operator_message=operator_message,
        )
        # Serialize all inference through one shared model/session.
        with self._infer_lock:
            last_exc: Exception | None = None
            for attempt in range(2):
                try:
                    response = self._session.post(
                        self._url("/v1/chat/completions"),
                        json=payload,
                        timeout=self.settings.llm_request_timeout,
                    )
                    response.raise_for_status()
                    body = response.json()
                    last_exc = None
                    break
                except (requests.RequestException, ValueError) as exc:
                    last_exc = exc
                    if isinstance(exc, requests.HTTPError) and exc.response is not None:
                        detail = self._response_detail(exc.response)
                        status_code = exc.response.status_code
                        if status_code in (401, 403):
                            raise OllamaUnavailableError(
                                f"LiteLLM rejected the gateway API key (HTTP {status_code}). "
                                "Check LITELLM_MASTER_KEY and AETHER_LLM_API_KEY."
                            ) from exc
                        if status_code == 404 or (
                            "not found" in detail.lower() and "model" in detail.lower()
                        ):
                            raise OllamaModelNotFoundError(
                                f"Model alias '{self.settings.llm_model}' is not available "
                                f"through LiteLLM: {detail}"
                            ) from exc
                        if status_code in (400, 422) and attempt == 0 and (
                            "response_format" in detail.lower()
                            or "json_schema" in detail.lower()
                            or "json_object" in detail.lower()
                        ):
                            # Some LiteLLM/Ollama combinations support JSON mode but
                            # not the JSON-schema response_format variant. Keep the
                            # prompt and parser constrained, and retry in JSON mode.
                            payload["response_format"] = {"type": "json_object"}
                            continue
                        if status_code >= 500 and attempt == 0:
                            time.sleep(1.5)
                            continue
                    if isinstance(exc, (requests.Timeout, requests.ConnectionError)) and attempt == 0:
                        time.sleep(1.0)
                        continue
                    break
            if last_exc is not None:
                exc = last_exc
                if isinstance(exc, requests.HTTPError) and exc.response is not None and exc.response.status_code >= 500:
                    detail = self._response_detail(exc.response)
                    raise OllamaUnavailableError(
                        f"LiteLLM returned an internal error (HTTP {exc.response.status_code}). "
                        f"Check the LiteLLM and Ollama logs. {detail}".strip()
                    ) from exc
                raise OllamaUnavailableError(
                    self._friendly_connection_error(exc, self.settings.llm_gateway_url)
                    if isinstance(exc, requests.RequestException)
                    else "LiteLLM returned an invalid response."
                ) from exc

        choices = body.get("choices", [])
        if not isinstance(choices, list) or not choices:
            raise OllamaResponseError("LiteLLM returned no completion choices.")
        message = choices[0].get("message", {}) or {}
        content = message.get("content", "")
        if not isinstance(content, str):
            content = str(content)
        if not content.strip():
            raise OllamaResponseError("LiteLLM returned an empty response.")

        data = self._parse_content(content)
        latency_ms = int((time.perf_counter() - started) * 1000)
        priority = data.get("priority", "medium")
        if priority not in ("low", "medium", "high", "critical"):
            priority = "medium"
        return AgentDecision(
            message=str(data.get("message", ""))[:1200],
            reasoning=str(data.get("reasoning", ""))[:600],
            priority=priority,  # type: ignore[arg-type]
            action=self._coerce_action(data.get("action")),
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            latency_ms=latency_ms,
        )
