"""The conversation engine: classify -> collect slots -> self-service -> ticket or hand over to a person."""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from .data import ARTICLES
from .flows import FLOWS, NEEDS_SECURITY_REVIEW, SLOT_CHOICES, SLOT_QUESTION
from .itsm import Store, priority
from .nlu import IntentClassifier, extract, match_choice, redact_secrets

YES = re.compile(r"^\s*(yes|yep|yeah|sure|ok(ay)?|works?|solved|fixed|thanks|thank you|it did|that helped|resolved)\b", re.I)
NO = re.compile(r"^\s*(no|nope|nah|not really|didn'?t|did not|still|doesn'?t|does not|not solved|no luck)\b", re.I)
HANDOVER_WORDS = re.compile(r"\b(human|person|agent|operator|colleague)\b", re.I)


@dataclass
class Conv:
    id: str
    requester: str
    intent: str | None = None
    slots: dict[str, str] = field(default_factory=dict)
    step: str = "idle"  # idle | slot:<name> | solved? | done
    fallbacks: int = 0
    oos: int = 0
    run: int = 0  # flow counter, part of the ticket idempotency key
    urgent: bool = False
    impact: str = "single"
    damage: bool = False
    transcript: list[str] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Reply:
    text: str
    outcome: str = "continue"  # continue | resolved | ticket | handover | deflected | status
    ticket: str | None = None
    queue: str | None = None
    priority: str | None = None
    intent: str | None = None
    confidence: float | None = None


class Bot:
    def __init__(self, clf: IntentClassifier, store: Store, threshold: float = 0.45,
                 clock: Callable[[], datetime] | None = None) -> None:
        self.clf, self.store, self.threshold = clf, store, threshold
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.convs: dict[str, Conv] = {}
        self.lock = threading.Lock()
        self.latencies: list[float] = []

    # -- helpers ---------------------------------------------------------------
    def _conv(self, cid: str, requester: str) -> Conv:
        with self.lock:
            return self.convs.setdefault(cid, Conv(cid, requester))

    def _urgency(self, c: Conv) -> str:
        return "high" if (c.urgent or c.damage) else "medium" if c.intent in ("password_reset", "vpn_issue", "email_problem") else "low"

    def _ticket(self, c: Conv, queue: str, summary: str, labels: list[str]) -> Reply:
        prio = priority(self._urgency(c), c.impact)
        desc = "\n".join(c.transcript[-12:])
        t, _ = self.store.create(f"{c.id}:{c.run}", c.id, summary, desc, c.requester, queue, prio, labels, now=self.clock())
        c.step = "done"
        c.events.append({"event": "ticket", "key": t.key, "queue": queue, "priority": prio})
        return Reply(f"I created ticket {t.key} in the {queue} queue with priority {prio}. Target response time: {t.due_at[:16].replace('T', ' ')} UTC.",
                     "ticket", t.key, queue, prio, c.intent)

    def _handover(self, c: Conv, reason: str) -> Reply:
        r = self._ticket(c, "Service Desk L1", f"Handover from bot: {reason}", ["handover", reason.replace(" ", "-")])
        r.outcome = "handover"
        r.text = f"I am passing you to a service desk colleague. Ticket {r.ticket} has the whole conversation, so you will not need to repeat it."
        c.events.append({"event": "handover", "reason": reason})
        return r

    # -- main entry ------------------------------------------------------------
    def handle(self, cid: str, text: str, requester: str = "user") -> Reply:
        t0 = time.perf_counter()
        try:
            return self._handle(cid, text, requester)
        finally:
            self.latencies.append(time.perf_counter() - t0)

    def _handle(self, cid: str, text: str, requester: str) -> Reply:
        c = self._conv(cid, requester)
        clean = redact_secrets(text)
        c.transcript.append(f"user: {clean}")
        r = self._route(c, clean)
        c.transcript.append(f"bot: {r.text}")
        return r

    def _route(self, c: Conv, text: str) -> Reply:
        ent = extract(text)
        c.urgent, c.damage = c.urgent or ent.urgent, c.damage or ent.damage
        if ent.impact != "single":
            c.impact = ent.impact
        if c.step == "done":  # a new topic after a finished one
            c.step, c.intent, c.slots, c.fallbacks, c.urgent, c.impact, c.damage = "idle", None, {}, 0, ent.urgent, ent.impact, ent.damage
            c.run += 1
        if c.step == "solved?":
            if YES.search(text):
                c.step = "done"
                c.events.append({"event": "resolved_by_bot", "intent": c.intent})
                return Reply("Great, I am glad it is solved. Anything else?", "resolved", intent=c.intent)
            if NO.search(text):
                f = FLOWS[c.intent or ""]
                return self._finish_flow(c, f.ticket_queue or "Service Desk L1", f.summary)
        if c.step.startswith("slot:"):
            name = c.step.split(":", 1)[1]
            val = match_choice(text, SLOT_CHOICES[name])
            if val:
                c.slots[name] = val
                return self._advance(c)
            if HANDOVER_WORDS.search(text):
                return self._handover(c, "user asked for a person")
            c.fallbacks += 1
            if c.fallbacks >= 2:
                return self._handover(c, "could not understand answer")
            return Reply("Sorry, I did not catch that. " + SLOT_QUESTION[name], intent=c.intent)

        pred = self.clf.predict(text)
        c.events.append({"event": "nlu", "intent": pred.intent, "confidence": round(pred.confidence, 3)})
        if pred.confidence < self.threshold:
            c.fallbacks += 1
            if c.fallbacks >= 2:
                return self._handover(c, "low confidence twice")
            a, b = (p[0].replace("_", " ") for p in pred.top2)
            return Reply(f"I am not sure I understood. Is it about {a} or {b}? Please rephrase in a few words.", "continue", confidence=pred.confidence)
        c.fallbacks = 0
        intent = pred.intent
        if intent == "human_request":
            return self._handover(c, "user asked for a person")
        if intent == "out_of_scope":
            c.oos += 1
            c.events.append({"event": "deflected"})
            if c.oos >= 2:
                c.oos = 0
                return Reply("I can only help with IT topics. Would you like me to connect you to a colleague? Say 'agent' if yes.", "deflected", intent=intent)
            return Reply("I can only help with IT service desk topics: passwords, VPN, software, access, hardware, email, printers, meeting rooms and ticket status.", "deflected", intent=intent)
        c.oos = 0
        if intent == "ticket_status":
            key = ent.ticket
            if not key:
                return Reply("Which ticket? Please give me the number, for example SD-1042.", intent=intent)
            t = self.store.get(key)
            if not t:
                return Reply(f"I cannot find ticket {key}. Please check the number.", "status", intent=intent)
            c.events.append({"event": "status", "key": key})
            return Reply(f"Ticket {t.key} is '{t.status}' in {t.queue}, priority {t.priority}, target {t.due_at[:16].replace('T', ' ')} UTC.", "status", t.key, t.queue, t.priority, intent)
        c.intent, c.slots = intent, {}
        for name in FLOWS[intent].slots:
            v = getattr(ent, name, None)
            if v:
                c.slots[name] = v
        return self._advance(c)

    def _advance(self, c: Conv) -> Reply:
        f = FLOWS[c.intent or ""]
        for name in f.slots:
            if name not in c.slots:
                c.step = f"slot:{name}"
                return Reply(SLOT_QUESTION[name], intent=c.intent)
        if c.intent == "software_install" and c.slots["software"] in NEEDS_SECURITY_REVIEW:
            r = self._ticket(c, "Security Review", f"{f.summary}: {c.slots['software']} (needs security review)", ["needs-approval"])
            r.text = f"{c.slots['software']} needs a security review first. " + r.text
            return r
        if f.direct_ticket:
            what = c.slots.get("software") or c.slots.get("resource") or ""
            summary = f"{f.summary}: {what}".strip(": ")
            labels = ["manager-approval"] if c.intent == "access_request" else []
            r = self._ticket(c, f.ticket_queue or "Service Desk L1", summary, labels)
            if c.intent == "hardware_issue":
                r.text = ARTICLES["hardware_issue"] + " " + r.text
            if c.intent == "access_request":
                r.text += " Your manager will be asked to approve it."
            return r
        c.step = "solved?"
        return Reply(ARTICLES[f.article or ""] + " Did this solve your problem?", intent=c.intent)

    def _finish_flow(self, c: Conv, queue: str, summary: str) -> Reply:
        extra = f" ({c.slots['system']})" if "system" in c.slots else ""
        return self._ticket(c, queue, summary + extra, ["self-service-failed"])

    # -- metrics ---------------------------------------------------------------
    def p95_ms(self) -> float:
        xs = sorted(self.latencies)
        return 1000 * xs[int(0.95 * (len(xs) - 1))] if xs else 0.0
