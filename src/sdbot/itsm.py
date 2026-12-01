"""A small ITSM ticket store (SQLite): queues, priority matrix, SLA, workflow transitions, history, idempotent create."""
from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

QUEUES = ["Service Desk L1", "Access Management", "Hardware", "Network", "Messaging", "Security Review"]
SLA_HOURS = {"P1": 1, "P2": 4, "P3": 8, "P4": 24}
TRANSITIONS = {
    "New": {"In Progress", "Resolved"},
    "In Progress": {"Waiting for customer", "Resolved"},
    "Waiting for customer": {"In Progress", "Resolved"},
    "Resolved": {"Closed", "In Progress"},  # reopen allowed
    "Closed": set(),
}
# urgency x impact -> priority (ITIL-style matrix)
MATRIX = {("high", "org"): "P1", ("high", "group"): "P1", ("high", "single"): "P2",
          ("medium", "org"): "P1", ("medium", "group"): "P2", ("medium", "single"): "P3",
          ("low", "org"): "P2", ("low", "group"): "P3", ("low", "single"): "P4"}


def priority(urgency: str, impact: str) -> str:
    return MATRIX[(urgency, impact)]


class WorkflowError(ValueError):
    pass


@dataclass
class Ticket:
    key: str
    conversation_id: str
    summary: str
    description: str
    requester: str
    queue: str
    priority: str
    status: str
    created_at: str
    due_at: str
    labels: list[str]

    @staticmethod
    def from_row(r: sqlite3.Row) -> "Ticket":
        d = dict(r)
        d["labels"] = json.loads(d["labels"])
        d.pop("id", None)
        d.pop("idem", None)
        return Ticket(**d)


class Store:
    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL") if path != ":memory:" else None
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, idem TEXT UNIQUE, key TEXT UNIQUE,
              conversation_id TEXT, summary TEXT, description TEXT, requester TEXT, queue TEXT, priority TEXT, status TEXT,
              created_at TEXT, due_at TEXT, labels TEXT);
            CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, at TEXT, what TEXT);
            """)

    def create(self, idem: str, conversation_id: str, summary: str, description: str, requester: str, queue: str,
               prio: str, labels: list[str] | None = None, now: datetime | None = None) -> tuple[Ticket, bool]:
        """Returns (ticket, created). The same idempotency key never creates a second ticket."""
        if queue not in QUEUES:
            raise WorkflowError(f"unknown queue {queue!r}")
        if prio not in SLA_HOURS:
            raise WorkflowError(f"unknown priority {prio!r}")
        now = now or datetime.now(timezone.utc)
        with self.lock:
            row = self.db.execute("SELECT * FROM tickets WHERE idem=?", (idem,)).fetchone()
            if row:
                return Ticket.from_row(row), False
            cur = self.db.execute(
                "INSERT INTO tickets(idem,key,conversation_id,summary,description,requester,queue,priority,status,created_at,due_at,labels) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (idem, "pending", conversation_id, summary, description, requester, queue, prio, "New", now.isoformat(),
                 (now + timedelta(hours=SLA_HOURS[prio])).isoformat(), json.dumps(labels or [])))
            key = f"SD-{1000 + cur.lastrowid}"  # type: ignore[operator]
            self.db.execute("UPDATE tickets SET key=? WHERE id=?", (key, cur.lastrowid))
            self.db.execute("INSERT INTO history(key,at,what) VALUES(?,?,?)", (key, now.isoformat(), f"created in {queue} as {prio}"))
            self.db.commit()
            return Ticket.from_row(self.db.execute("SELECT * FROM tickets WHERE key=?", (key,)).fetchone()), True

    def get(self, key: str) -> Ticket | None:
        with self.lock:
            r = self.db.execute("SELECT * FROM tickets WHERE key=?", (key.upper(),)).fetchone()
        return Ticket.from_row(r) if r else None

    def transition(self, key: str, new: str, now: datetime | None = None) -> Ticket:
        now = now or datetime.now(timezone.utc)
        with self.lock:
            r = self.db.execute("SELECT * FROM tickets WHERE key=?", (key,)).fetchone()
            if not r:
                raise WorkflowError(f"no ticket {key}")
            if new not in TRANSITIONS.get(r["status"], set()):
                raise WorkflowError(f"{r['status']} -> {new} is not allowed")
            self.db.execute("UPDATE tickets SET status=? WHERE key=?", (new, key))
            self.db.execute("INSERT INTO history(key,at,what) VALUES(?,?,?)", (key, now.isoformat(), f"{r['status']} -> {new}"))
            self.db.commit()
            return Ticket.from_row(self.db.execute("SELECT * FROM tickets WHERE key=?", (key,)).fetchone())

    def history(self, key: str) -> list[str]:
        with self.lock:
            return [r["what"] for r in self.db.execute("SELECT what FROM history WHERE key=? ORDER BY id", (key,))]

    def all(self) -> list[Ticket]:
        with self.lock:
            return [Ticket.from_row(r) for r in self.db.execute("SELECT * FROM tickets ORDER BY id")]

    def stats(self) -> dict[str, Any]:
        ts = self.all()
        return {"total": len(ts), "by_queue": {q: sum(t.queue == q for t in ts) for q in QUEUES}}
