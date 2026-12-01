import threading
from datetime import datetime, timezone

import pytest

from sdbot.itsm import MATRIX, SLA_HOURS, TRANSITIONS, Store, WorkflowError, priority


@pytest.mark.parametrize("u,i,p", [(u, i, p) for (u, i), p in MATRIX.items()])
def test_priority_matrix_is_monotone(u, i, p):
    order = {"low": 0, "medium": 1, "high": 2}
    imp = {"single": 0, "group": 1, "org": 2}
    rank = {"P4": 0, "P3": 1, "P2": 2, "P1": 3}
    # raising urgency or impact never lowers the priority
    for u2 in order:
        for i2 in imp:
            if order[u2] >= order[u] and imp[i2] >= imp[i]:
                assert rank[priority(u2, i2)] >= rank[p]


def test_matrix_corners():
    assert priority("high", "org") == "P1" and priority("low", "single") == "P4"


def test_sla_due_date():
    s = Store()
    t0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    t, created = s.create("k1", "c1", "x", "d", "u", "Network", "P2", now=t0)
    assert created and t.due_at.startswith("2026-12-01T13:00") and SLA_HOURS["P2"] == 4 and t.status == "New"


def test_create_is_idempotent():
    s = Store()
    a, c1 = s.create("same", "c", "x", "d", "u", "Hardware", "P3")
    b, c2 = s.create("same", "c", "x", "d", "u", "Hardware", "P3")
    assert c1 and not c2 and a.key == b.key and len(s.all()) == 1


def test_unknown_queue_or_priority_rejected():
    s = Store()
    with pytest.raises(WorkflowError):
        s.create("a", "c", "x", "d", "u", "Nope", "P3")
    with pytest.raises(WorkflowError):
        s.create("b", "c", "x", "d", "u", "Network", "P9")


EXPECTED = {"New": {"In Progress", "Resolved"}, "In Progress": {"Waiting for customer", "Resolved"},
            "Waiting for customer": {"In Progress", "Resolved"}, "Resolved": {"Closed", "In Progress"}, "Closed": set()}


def test_every_allowed_and_forbidden_transition():
    assert TRANSITIONS == EXPECTED  # the table itself is pinned, so it cannot be loosened silently
    states = list(EXPECTED)
    for src in states:
        for dst in states:
            s = Store()
            t, _ = s.create("k", "c", "x", "d", "u", "Network", "P3")
            # walk to src along a legal path
            path = {"New": [], "In Progress": ["In Progress"], "Waiting for customer": ["In Progress", "Waiting for customer"],
                    "Resolved": ["Resolved"], "Closed": ["Resolved", "Closed"]}[src]
            for p in path:
                s.transition(t.key, p)
            if dst in EXPECTED[src]:
                assert s.transition(t.key, dst).status == dst
            else:
                with pytest.raises(WorkflowError):
                    s.transition(t.key, dst)


def test_history_records_changes():
    s = Store()
    t, _ = s.create("k", "c", "x", "d", "u", "Network", "P3")
    s.transition(t.key, "In Progress")
    assert s.history(t.key) == ["created in Network as P3", "New -> In Progress"]


def test_keys_are_unique_under_concurrency():
    s = Store()
    keys = []

    def work(n):
        for j in range(25):
            keys.append(s.create(f"{n}-{j}", "c", "x", "d", "u", "Network", "P3")[0].key)

    ths = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    assert len(keys) == 200 and len(set(keys)) == 200
