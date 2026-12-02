"""Optional SQLite persistence for AETHER.

The simulation engine stays the single source of truth. This module only
serializes the engine at explicit checkpoints so a colony survives a backend
restart, and appends events/decisions to queryable tables for later analysis.

Standard-library ``sqlite3`` only — no extra service, driver, or ORM.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..models import AgentDecision, ColonyEvent

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS colony_state (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    updated_at  TEXT NOT NULL,
    payload     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS colony_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id    TEXT NOT NULL,
    sol         INTEGER NOT NULL,
    clock       TEXT NOT NULL,
    kind        TEXT NOT NULL,
    title       TEXT NOT NULL,
    detail      TEXT NOT NULL,
    facility    TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_decisions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id    TEXT NOT NULL,
    sol         INTEGER NOT NULL,
    clock       TEXT NOT NULL,
    message     TEXT NOT NULL,
    reasoning   TEXT NOT NULL,
    priority    TEXT NOT NULL,
    action_type TEXT NOT NULL,
    target      TEXT NOT NULL,
    intensity   REAL NOT NULL,
    outcome     TEXT NOT NULL,
    latency_ms  INTEGER,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_recorded ON colony_events(recorded_at);
CREATE INDEX IF NOT EXISTS idx_decisions_agent ON agent_decisions(agent_id, recorded_at);
"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ColonyStore:
    """Thin SQLite wrapper. One short-lived connection per operation."""

    def __init__(self, db_path: str | Path) -> None:
        path = Path(db_path)
        if not path.is_absolute():
            # Resolve relative paths against the backend/ directory, not the
            # process working directory.
            path = Path(__file__).resolve().parents[2] / path
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.executescript(SCHEMA)

    # ------------------------------------------------------------------ plumbing
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        # PRAGMAs are per-connection (except journal_mode, which is stored in
        # the database file). Without synchronous=NORMAL on every connection,
        # each short-lived write connection falls back to FULL and pays an
        # fsync on commit — tens of milliseconds per row on Windows.
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def _write(self, sql: str, params: tuple[Any, ...]) -> None:
        with self._connect() as conn:
            conn.execute(sql, params)

    # -------------------------------------------------------------------- state
    def load_state(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM colony_state WHERE id = 1").fetchone()
        if not row:
            return None
        try:
            payload = json.loads(row["payload"])
        except (TypeError, ValueError):
            logger.exception("Stored colony state is not valid JSON; ignoring it.")
            return None
        return payload if isinstance(payload, dict) else None

    def save_state(self, payload: dict[str, Any]) -> None:
        self._write(
            """
            INSERT INTO colony_state (id, updated_at, payload) VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                updated_at = excluded.updated_at,
                payload = excluded.payload
            """,
            (_utcnow(), json.dumps(payload, ensure_ascii=False)),
        )

    # --------------------------------------------------------------------- logs
    def append_event(self, event: ColonyEvent) -> None:
        self._write(
            """
            INSERT INTO colony_events
                (event_id, sol, clock, kind, title, detail, facility, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.id,
                event.sol,
                event.clock,
                event.kind,
                event.title,
                event.detail,
                event.facility,
                _utcnow(),
            ),
        )

    def append_decision(
        self,
        agent_id: str,
        decision: AgentDecision,
        outcome: str,
        sol: int,
        clock: str,
    ) -> None:
        action = decision.action
        self._write(
            """
            INSERT INTO agent_decisions
                (agent_id, sol, clock, message, reasoning, priority,
                 action_type, target, intensity, outcome, latency_ms, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                agent_id,
                sol,
                clock,
                decision.message,
                decision.reasoning,
                decision.priority,
                action.type,
                action.target,
                action.intensity,
                outcome,
                decision.latency_ms,
                _utcnow(),
            ),
        )

    # -------------------------------------------------------------------- admin
    def reset(self, keep_logs: bool = False) -> None:
        """Delete the saved colony. Event/decision logs are cleared too unless ``keep_logs=True``."""
        with self._connect() as conn:
            conn.execute("DELETE FROM colony_state")
            if not keep_logs:
                conn.execute("DELETE FROM colony_events")
                conn.execute("DELETE FROM agent_decisions")

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            events = conn.execute("SELECT COUNT(*) FROM colony_events").fetchone()[0]
            decisions = conn.execute("SELECT COUNT(*) FROM agent_decisions").fetchone()[0]
            saved = conn.execute("SELECT updated_at FROM colony_state WHERE id = 1").fetchone()
        return {
            "path": str(self.path),
            "saved_at": saved["updated_at"] if saved else None,
            "events_logged": events,
            "decisions_logged": decisions,
        }
