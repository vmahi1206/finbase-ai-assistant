import threading
import sys
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.main import app
from app.routes import api
from app.core.config import config


class FakeSessions:
    def __init__(self):
        self.data = {}

    def create_session(self):
        from app.schemas.conversation_schema import ConversationSession
        s = ConversationSession()
        self.data[s.session_id] = s
        return s

    def get_session(self, sid):
        return self.data.get(sid)

    def list_messages(self, sid):
        if sid not in self.data:
            raise KeyError(sid)
        return self.data[sid].messages

    def delete_session(self, sid):
        return self.data.pop(sid, None) is not None


class FakeRag:
    def answer_question(self, question, session_id):
        return {"session_id": session_id, "message_id": "msg-1", "rewritten_question": question, "total_latency": .02, "retrieval_mode": "hybrid", "token_usage": {"total_tokens": 10}, "limitations": [], "answer": {"answer": "Please consult the cited policy excerpt.", "status": "answered", "citations": [{"source_id": "S1", "source_filename": "policy.pdf", "document_title": "Policy", "source_pages": [], "page_start": 1, "supporting_claim": "Policy excerpt"}]}}


def setup():
    api._auth.clear()
    api._rate.clear()
    app.state.bundle = {"session_manager": FakeSessions(), "rag_service": FakeRag(), "vector_store": SimpleNamespace(get_collection_info=lambda: {"count": 1254})}
    app.state.rag_slots = threading.BoundedSemaphore(config.max_concurrent_requests)
    return TestClient(app)


def new_session(client):
    data = client.post("/api/v1/sessions").json()
    return data["session_id"], data["session_token"]


def test_root_health_docs_categories_cors():
    c = setup()
    assert c.get("/").status_code == 200
    assert c.get("/health").json()["ready"]
    assert c.get("/docs").status_code == 200
    categories = c.get("/api/v1/categories").json()["categories"]
    assert len(categories) == 6 and "Fixed Deposits & Wealth Products" in categories
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173"):
        assert c.options("/api/v1/chat", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}).headers["access-control-allow-origin"] == origin


def test_chat_validation_and_citations():
    c = setup(); sid, token = new_session(c); h = {"X-Session-Token": token}
    r = c.post("/api/v1/chat", json={"question": "fees?", "session_id": sid}, headers=h)
    assert r.status_code == 200 and r.json()["citations"][0]["page_verified"] is False
    assert r.json()["answer"] == "Please consult the cited policy excerpt."
    assert c.post("/api/v1/chat", json={"question": "  ", "session_id": sid}, headers=h).status_code == 422
    old = config.max_input_length; config.max_input_length = 2
    try:
        assert c.post("/api/v1/chat", json={"question": "large", "session_id": sid}, headers=h).status_code == 413
    finally:
        config.max_input_length = old


def test_session_followup_history_delete_and_ownership():
    c = setup(); sid, token = new_session(c); h = {"X-Session-Token": token}
    assert c.post("/api/v1/chat", json={"question": "first", "session_id": sid}, headers=h).status_code == 200
    assert c.post("/api/v1/chat", json={"question": "follow-up", "session_id": sid}, headers=h).json()["session_id"] == sid
    assert c.get(f"/api/v1/sessions/{sid}/history", headers=h).status_code == 200
    assert c.get(f"/api/v1/sessions/{sid}/history", headers={"X-Session-Token": "wrong"}).status_code == 403
    assert c.delete(f"/api/v1/sessions/{sid}", headers=h).status_code == 200
    assert c.get(f"/api/v1/sessions/{sid}/history", headers=h).status_code == 403


def test_rate_limit_and_expired_session():
    c = setup(); sid, token = new_session(c); h = {"X-Session-Token": token}
    old = config.rate_limit_requests; config.rate_limit_requests = 1
    try:
        assert c.post("/api/v1/chat", json={"question": "one", "session_id": sid}, headers=h).status_code == 200
        assert c.post("/api/v1/chat", json={"question": "two", "session_id": sid}, headers=h).status_code == 429
    finally:
        config.rate_limit_requests = old
    # Session manager eviction/expiry is surfaced without exposing session content.
    app.state.bundle["session_manager"].delete_session(sid)
    assert c.post("/api/v1/chat", json={"question": "again", "session_id": sid}, headers=h).status_code == 404


def test_structured_unsupported_and_upstream_failure():
    c = setup(); sid, token = new_session(c); h = {"X-Session-Token": token}
    class Unsupported:
        def answer_question(self, question, session_id):
            return {"answer": {"status": "out_of_scope", "answer": "I can help with FinBase policy questions.", "citations": []}, "session_id": session_id}
    app.state.bundle["rag_service"] = Unsupported()
    assert c.post("/api/v1/chat", json={"question": "weather", "session_id": sid}, headers=h).json()["status"] == "out_of_scope"
    class Failed:
        def answer_question(self, question, session_id):
            return {"answer": {"status": "error", "answer": "provider details omitted", "citations": []}, "session_id": session_id}
    app.state.bundle["rag_service"] = Failed()
    r = c.post("/api/v1/chat", json={"question": "policy?", "session_id": sid}, headers=h)
    assert r.status_code == 503 and "provider details" not in r.text


def test_citation_uses_only_verified_page_list_after_faq_merge():
    c = setup(); sid, token = new_session(c)
    class PageRag:
        def answer_question(self, question, session_id):
            return {"session_id": session_id, "answer": {"status": "answered", "answer": "Supported [S1]", "citations": [{"source_id": "S1", "source_filename": "sample.pdf", "document_title": "Policy", "supporting_claim": "Excerpt"}]}, "sources": [{"source_id": "S1", "source_filename": "sample.pdf", "document_title": "Policy", "source_pages": [1, 9], "verified_source_pages": [9], "page_verified": True}]}
    app.state.bundle["rag_service"] = PageRag()
    r = c.post("/api/v1/chat", json={"question": "Policy?", "session_id": sid}, headers={"X-Session-Token": token})
    assert r.json()["citations"][0]["page_verified"] is True
    assert r.json()["citations"][0]["page_number"] == 9
