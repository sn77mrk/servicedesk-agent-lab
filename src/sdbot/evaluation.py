"""Evaluation: NLU metrics, scripted-user conversation tests, and a simulated month of traffic for the analytics."""
from __future__ import annotations

import math
import random
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from sklearn.metrics import f1_score

from .bot import Bot
from .data import INTENTS, Utt
from .flows import FLOWS
from .itsm import SLA_HOURS, Store
from .nlu import IntentClassifier

EXPECTED_QUEUE = {i: f.ticket_queue for i, f in FLOWS.items()}


def nlu_eval(clf: IntentClassifier, sets: dict[str, list[Utt]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in ("test_seen", "test_unseen"):
        t = sets[name]
        pr = clf.predict_proba([u.text for u in t])
        pred = [clf.classes[i] for i in pr.argmax(1)]
        gold = [u.intent for u in t]
        conf = pr.max(1)
        acc = float(np.mean([p == g for p, g in zip(pred, gold)]))
        conf_pairs = Counter((g, p) for g, p in zip(gold, pred) if g != p).most_common(5)
        sweep = []
        for thr in (0.0, 0.3, 0.45, 0.6, 0.75):
            keep = conf >= thr
            sweep.append({"threshold": thr, "coverage": round(float(keep.mean()), 3),
                          "accuracy_when_answered": round(float(np.mean([p == g for p, g, k in zip(pred, gold, keep) if k])), 3) if keep.any() else None})
        out[name] = {"n": len(t), "accuracy": round(acc, 3), "macro_f1": round(float(f1_score(gold, pred, average="macro")), 3),
                     "top_confusions": [{"gold": g, "pred": p, "n": n} for (g, p), n in conf_pairs], "confidence_sweep": sweep}
    return out


P_SOLVE = {"password_reset": 0.55, "vpn_issue": 0.40, "email_problem": 0.45, "printer_issue": 0.40, "meeting_room": 0.80}


def scripted_user(bot: Bot, u: Utt, cid: str, rng: random.Random) -> dict[str, Any]:
    """Plays one conversation: gives slot answers from the ground truth, says whether the article helped."""
    r = bot.handle(cid, u.text)
    turns = 1
    while r.outcome == "continue" and turns < 8:
        if "Did this solve" in r.text:
            msg = "yes that helped" if rng.random() < P_SOLVE.get(u.intent, 0.4) else "no, still the same"
        elif "Which software" in r.text:
            msg = u.slots.get("software", "Python")
        elif "Which resource" in r.text:
            msg = u.slots.get("resource", "the Jira project PAY")
        elif "Which system" in r.text:
            msg = u.slots.get("system", "Windows")
        else:
            msg = u.text + " please"  # rephrase once
        r = bot.handle(cid, msg)
        turns += 1
    return {"intent": u.intent, "outcome": r.outcome, "queue": r.queue, "priority": r.priority, "turns": turns}


def expected_ok(u: Utt, res: dict[str, Any]) -> bool:
    i, o = u.intent, str(res["outcome"])
    if i == "out_of_scope":
        return o == "deflected"
    if i == "human_request":
        return o == "handover"
    if i == "ticket_status":
        return o == "status"
    if o == "resolved":
        return i in P_SOLVE
    exp = EXPECTED_QUEUE[i]
    if i == "software_install" and u.slots.get("software") in {"Docker", "Postman"}:
        exp = "Security Review"
    return bool(o == "ticket" and res["queue"] == exp)


def conversation_eval(clf: IntentClassifier, utts: list[Utt], seed: int = 3) -> dict[str, Any]:
    rng = random.Random(seed)
    store = Store()
    bot = Bot(clf, store)
    rows = []
    for k, u in enumerate(utts):
        if u.intent == "ticket_status":  # the ticket must exist
            store.create(f"seed{k}", "seed", "x", "x", "u", "Service Desk L1", "P3", now=None)
        res = scripted_user(bot, u, f"c{k}", rng)
        res["ok"] = expected_ok(u, res)
        rows.append(res)
    by_i = {i: round(float(np.mean([r["ok"] for r in rows if r["intent"] == i])), 3) for i in INTENTS}
    return {"n": len(rows), "correct_outcome": round(float(np.mean([r["ok"] for r in rows])), 3), "by_intent": by_i,
            "outcomes": dict(Counter(r["outcome"] for r in rows)), "avg_turns": round(statistics.fmean(r["turns"] for r in rows), 2),
            "p95_turn_ms": round(bot.p95_ms(), 2)}


# -- a simulated month, for the analytics ----------------------------------------------------------------------
MEDIAN_H = {"Service Desk L1": 3, "Access Management": 5, "Hardware": 20, "Network": 8, "Messaging": 6, "Security Review": 30}
PRIO_FACTOR = {"P1": 0.2, "P2": 0.5, "P3": 1.0, "P4": 1.5}
MIX = {"password_reset": .2, "vpn_issue": .12, "software_install": .12, "access_request": .1, "hardware_issue": .07, "email_problem": .1,
       "printer_issue": .06, "meeting_room": .05, "ticket_status": .06, "human_request": .03, "out_of_scope": .09}


def simulate_month(clf: IntentClassifier, pool: list[Utt], n: int = 1500, seed: int = 11) -> dict[str, Any]:
    rng = random.Random(seed)
    start = datetime(2026, 11, 2, 7, 0, tzinfo=timezone.utc)
    cur = {"t": start}
    store = Store()
    bot = Bot(clf, store, clock=lambda: cur["t"])
    by_intent: dict[str, list[Utt]] = {}
    for u in pool:
        by_intent.setdefault(u.intent, []).append(u)
    days = [start + timedelta(days=d) for d in range(30) if (start + timedelta(days=d)).weekday() < 5]
    conv: list[dict[str, Any]] = []
    for k in range(n):
        day = rng.choice(days)
        t = day + timedelta(hours=rng.triangular(0, 10, 3), minutes=rng.random() * 59)
        cur["t"] = t
        intent = rng.choices(list(MIX), weights=list(MIX.values()))[0]
        u = rng.choice(by_intent[intent])
        if intent == "ticket_status":
            store.create(f"s{k}", "seed", "x", "x", "u", "Service Desk L1", "P3", now=t)
        res = scripted_user(bot, u, f"m{k}", rng)
        res.update({"day": t.date().isoformat(), "hour": t.hour})
        conv.append(res)
    tickets = store.all()
    sla = []
    for tk in tickets:
        hrs = rng.lognormvariate(math.log(MEDIAN_H[tk.queue] * PRIO_FACTOR[tk.priority]), 0.7)
        sla.append({"queue": tk.queue, "priority": tk.priority, "hours": hrs, "breach": hrs > SLA_HOURS[tk.priority]})
    total = len(conv)
    oc = Counter(c["outcome"] for c in conv)
    daily = Counter(c["day"] for c in conv)
    ho = Counter(l for tk in tickets for l in tk.labels if l.startswith(("user-", "low-", "could-")))
    return {
        "assumptions": "Traffic, user behaviour (P_SOLVE) and ticket resolution times are SIMULATED with fixed parameters; only the bot and the store are real code.",
        "conversations": total, "outcomes": dict(oc),
        "containment_rate": round((oc["resolved"] + oc["deflected"] + oc["status"]) / total, 3),
        "self_service_resolution_rate": round(oc["resolved"] / total, 3),
        "handover_rate": round(oc["handover"] / total, 3), "ticket_rate": round(oc["ticket"] / total, 3),
        "top_intents": Counter(c["intent"] for c in conv).most_common(6),
        "daily_volume": dict(sorted(daily.items())),
        "tickets": {"total": len(tickets), "by_queue": store.stats()["by_queue"], "by_priority": dict(Counter(t.priority for t in tickets))},
        "sla": {"breach_rate": round(float(np.mean([s["breach"] for s in sla])), 3) if sla else 0.0,
                "by_priority": {p: round(float(np.mean([s["breach"] for s in sla if s["priority"] == p])), 3) for p in SLA_HOURS if any(s["priority"] == p for s in sla)}},
        "handover_reasons": dict(ho),
    }
