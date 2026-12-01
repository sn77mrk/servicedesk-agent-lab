from fastapi.testclient import TestClient

from sdbot.api import create_app


def test_message_flow_and_ticket_lookup(bot):
    c = TestClient(create_app(bot))
    assert c.get("/healthz").json() == {"status": "ok"}
    r = c.post("/message", json={"conversation_id": "x1", "text": "please install Docker on my laptop"}).json()
    assert r["outcome"] == "ticket" and r["queue"] == "Security Review"
    assert c.get(f"/tickets/{r['ticket']}").json()["status"] == "New"
    assert c.get("/tickets/SD-424242").status_code == 404


def test_validation(bot):
    c = TestClient(create_app(bot))
    assert c.post("/message", json={"conversation_id": "bad id!", "text": "hi"}).status_code == 422
    assert c.post("/message", json={"conversation_id": "ok", "text": ""}).status_code == 422
