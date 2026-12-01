"""Intent classification (TF-IDF word + char n-grams, logistic regression) and rule-based entity extraction."""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from .data import RESOURCES, SOFTWARE, SYSTEMS


@dataclass
class Prediction:
    intent: str
    confidence: float
    top2: list[tuple[str, float]]


class IntentClassifier:
    def __init__(self, c: float = 20.0, seed: int = 0) -> None:
        feats = FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True)),
        ])
        self.pipe = Pipeline([("f", feats), ("m", LogisticRegression(C=c, max_iter=2000, random_state=seed))])

    def fit(self, texts: list[str], labels: list[str]) -> "IntentClassifier":
        self.pipe.fit(texts, labels)
        return self

    @property
    def classes(self) -> list[str]:
        return list(self.pipe.classes_)

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.pipe.predict_proba(texts))

    def predict(self, text: str) -> Prediction:
        p = self.predict_proba([text])[0]
        order = np.argsort(-p)
        cls = self.classes
        return Prediction(cls[order[0]], float(p[order[0]]), [(cls[i], float(p[i])) for i in order[:2]])


# -- entities ----------------------------------------------------------------------------------------------------
def _near(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    s, l = sorted((a, b), key=len)
    i = 0
    while i < len(s) and s[i] == l[i]:
        i += 1
    return s[i:] == l[i + 1 :]


def match_choice(text: str, choices: list[str]) -> str | None:
    """Return the choice mentioned in text (case-insensitive, tolerant to one typo in long words)."""
    t = text.lower()
    for c in sorted(choices, key=len, reverse=True):
        if c.lower() in t:
            return c
    words = re.findall(r"[a-z0-9]+", t)
    for c in choices:
        cw = re.findall(r"[a-z0-9]+", c.lower())
        if cw and all(any(_near(w, x) for w in words) for x in cw):
            return c
    return None


RESOURCE_KEYS = {"finance": RESOURCES[0], "jira": RESOURCES[1], "confluence": RESOURCES[2], "git": RESOURCES[3], "mailbox": RESOURCES[4]}
URGENT = re.compile(r"\b(urgent|cannot work|can't work|blocks?|blocked|production|asap|immediately)\b", re.I)
IMPACT_GROUP = re.compile(r"\b(team|colleagues|department|everyone|several people|whole)\b", re.I)
IMPACT_ORG = re.compile(r"\b(all employees|whole company|entire office|everyone in the company|company-wide)\b", re.I)
DAMAGE = re.compile(r"\b(broken|smoke|smoking|liquid|spilled|fire|burnt|cracked)\b", re.I)
TICKET = re.compile(r"\bSD-(\d{1,6})\b", re.I)
SECRET = re.compile(r"(password|passwd|pwd|pin|token)\s*(is|:|=)\s*\S+", re.I)


def redact_secrets(text: str) -> str:
    """Users paste passwords into chat windows; they must never reach logs or tickets."""
    return SECRET.sub(lambda m: f"{m.group(1)} {m.group(2)} [redacted]", text)


@dataclass
class Entities:
    software: str | None = None
    resource: str | None = None
    system: str | None = None
    floor: str | None = None
    ticket: str | None = None
    urgent: bool = False
    impact: str = "single"  # single | group | org
    damage: bool = False


def extract(text: str) -> Entities:
    e = Entities()
    e.software = match_choice(text, SOFTWARE)
    low = text.lower()
    for k, v in RESOURCE_KEYS.items():
        if k in low:
            e.resource = v
            break
    e.system = match_choice(text, SYSTEMS)
    m = re.search(r"floor\s*(\d)", low)
    e.floor = m.group(1) if m else None
    t = TICKET.search(text)
    e.ticket = f"SD-{t.group(1)}" if t else None
    e.urgent = bool(URGENT.search(text))
    e.impact = "org" if IMPACT_ORG.search(text) else "group" if IMPACT_GROUP.search(text) else "single"
    e.damage = bool(DAMAGE.search(text))
    return e
