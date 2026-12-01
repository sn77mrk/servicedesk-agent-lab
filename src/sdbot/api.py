"""HTTP API: POST /message, GET /tickets/{key}, GET /healthz. The model is trained at start-up from synthetic data."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import data
from .bot import Bot
from .itsm import Store
from .nlu import IntentClassifier


class In(BaseModel):
    conversation_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=1000)
    requester: str = Field(default="user", max_length=64)


def build_bot(db: str = ":memory:") -> Bot:
    u = data.generate()
    clf = IntentClassifier().fit([x.text for x in u], [x.intent for x in u])
    return Bot(clf, Store(db))


def create_app(bot: Bot | None = None) -> FastAPI:
    app = FastAPI(title="service-desk-bot")
    app.state.bot = bot

    def get_bot() -> Bot:
        if app.state.bot is None:
            app.state.bot = build_bot()
        return app.state.bot  # type: ignore[no-any-return]

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/message")
    def message(m: In) -> dict[str, Any]:
        r = get_bot().handle(m.conversation_id, m.text, m.requester)
        return {"reply": r.text, "outcome": r.outcome, "ticket": r.ticket, "queue": r.queue, "priority": r.priority, "intent": r.intent}

    @app.get("/tickets/{key}")
    def ticket(key: str) -> dict[str, Any]:
        t = get_bot().store.get(key)
        if t is None:
            raise HTTPException(404, "ticket not found")
        return {"key": t.key, "status": t.status, "queue": t.queue, "priority": t.priority, "due_at": t.due_at, "labels": t.labels}
    return app
