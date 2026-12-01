import numpy as np
import pytest

from sdbot import nlu
from sdbot.nlu import IntentClassifier, extract, match_choice, redact_secrets


@pytest.fixture(scope="module")
def trained(sets):
    return IntentClassifier().fit([u.text for u in sets["train"]], [u.intent for u in sets["train"]])


def acc(clf, t):
    pr = clf.predict_proba([u.text for u in t])
    return float(np.mean([clf.classes[i] == u.intent for i, u in zip(pr.argmax(1), t)]))


def test_seen_phrasing_is_nearly_perfect(trained, sets):
    assert acc(trained, sets["test_seen"]) >= 0.95


def test_unseen_phrasing_regression_guard(trained, sets):
    # the honest number is ~0.73; this fails if a change makes generalisation clearly worse
    assert acc(trained, sets["test_unseen"]) >= 0.65


def test_confidence_is_informative(trained, sets):
    t = sets["test_unseen"]
    pr = trained.predict_proba([u.text for u in t])
    conf = pr.max(1)
    ok = np.array([trained.classes[i] == u.intent for i, u in zip(pr.argmax(1), t)])
    assert ok[conf >= 0.6].mean() > ok[conf < 0.45].mean() + 0.3


def test_unseen_templates_really_are_held_out(sets):
    train_t = {(u.intent, u.template) for u in sets["train"]}
    assert not any((u.intent, u.template) in train_t for u in sets["test_unseen"])


@pytest.mark.parametrize("text,expected", [("install Docker please", "Docker"), ("i need visual studio code", "Visual Studio Code"),
                                           ("need Pyhton for a project", "Python"), ("get power bi", "Power BI"), ("nothing here", None)])
def test_software_extraction_with_typos(text, expected):
    assert extract(text).software == expected


def test_entities_urgency_and_impact():
    e = extract("urgent: I cannot work, the whole team has the same problem on floor 4, ticket sd-123")
    assert e.urgent and e.impact == "group" and e.floor == "4" and e.ticket == "SD-123"
    assert extract("the entire office has no VPN").impact == "org"
    assert extract("my laptop screen is broken").damage and not extract("my laptop is slow").damage


def test_secrets_are_redacted():
    assert "hunter2" not in redact_secrets("my password is hunter2, help") and "[redacted]" in redact_secrets("PIN: 1234")
    assert redact_secrets("no secret here") == "no secret here"


def test_match_choice_prefers_longest_and_is_case_insensitive():
    assert match_choice("VISUAL STUDIO CODE", ["Visual Studio Code", "Git"]) == "Visual Studio Code"
    assert nlu.match_choice("zzz", ["Git"]) is None
