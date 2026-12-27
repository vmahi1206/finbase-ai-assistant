import hashlib
import hmac
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from app.core.config import config
from app.schemas.api_schema import ChatRequest, ChatResponse

log = logging.getLogger("finbase.api")
router = APIRouter()
_auth: dict[str, str] = {}
_auth_lock = threading.RLock()
_session_locks: defaultdict[str, threading.RLock] = defaultdict(threading.RLock)
_rate: defaultdict[str, deque] = defaultdict(deque)
_rate_lock = threading.Lock()


def _manager(request):
    return request.app.state.bundle["session_manager"]


def _authorize(request, session_id, token):
    try:
        UUID(session_id)
    except (ValueError, TypeError):
        raise HTTPException(404, detail={"error": "session_unavailable", "message": "Session unavailable or expired."})
    with _auth_lock:
        expected = _auth.get(session_id)
    if expected is None or not token or not hmac.compare_digest(expected, hashlib.sha256(token.encode()).hexdigest()):
        raise HTTPException(403, detail={"error": "unauthorized", "message": "Session authorization required."})
    if _manager(request).get_session(session_id) is None:
        _auth.pop(session_id, None)
        raise HTTPException(404, detail={"error": "session_unavailable", "message": "Session unavailable or expired."})


def session_token(request: Request, session_id: str, x_session_token: str | None = Header(default=None)):
    _authorize(request, session_id, x_session_token)
    return True


@router.post("/api/v1/sessions", status_code=201)
def create_session(request: Request):
    session = _manager(request).create_session()
    token = secrets.token_urlsafe(32)
    with _auth_lock:
        _auth[session.session_id] = hashlib.sha256(token.encode()).hexdigest()
    return {"session_id": session.session_id, "session_token": token, "expires_in_seconds": config.session_timeout_minutes * 60}


@router.post("/api/v1/chat", response_model=ChatResponse)
def chat(body: ChatRequest, request: Request, x_session_token: str | None = Header(default=None)):
    if len(body.question) > config.max_input_length:
        raise HTTPException(413, detail={"error": "question_too_long", "message": "Question exceeds the configured length limit."})
    peer = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _rate_lock:
        hits = _rate[peer]
        while hits and hits[0] <= now - config.rate_limit_window_seconds:
            hits.popleft()
        if len(hits) >= config.rate_limit_requests:
            raise HTTPException(429, detail={"error": "rate_limited", "message": "Too many requests. Please try again shortly."})
        hits.append(now)
    sid = body.session_id
    if sid:
        _authorize(request, sid, x_session_token)
    else:
        session = _manager(request).create_session()
        sid = session.session_id
        # New sessions must be explicitly created to obtain a credential.
        _manager(request).delete_session(sid)
        raise HTTPException(400, detail={"error": "session_required", "message": "Create a session and provide its ID and X-Session-Token."})
    lock = _session_locks[sid]
    with lock:
        if not request.app.state.rag_slots.acquire(timeout=0):
            raise HTTPException(503, detail={"error": "busy", "message": "Assistant is busy; retry shortly."})
        try:
            result = request.app.state.bundle["rag_service"].answer_question(body.question, session_id=sid)
        except Exception as exc:
            # Log only exception class: upstream messages can contain request data.
            log.warning("RAG request failed (%s)", type(exc).__name__)
            raise HTTPException(503, detail={"error": "upstream_unavailable", "message": "The assistant is temporarily unavailable."})
        finally:
            request.app.state.rag_slots.release()
    ar = result.get("answer") or {}
    if ar.get("status") == "error":
        raise HTTPException(503, detail={"error": "upstream_unavailable", "message": "The assistant could not complete this request. Please retry shortly."})
    citations = []
    source_details = {item.get("source_id"): item for item in result.get("sources", [])}
    for c in ar.get("citations", []):
        source = source_details.get(c.get("source_id"), {})
        pages = source.get("verified_source_pages") or []
        verified = source.get("page_verified") is True and bool(pages)
        citations.append({"source_id": c.get("source_id", ""), "source_filename": c.get("source_filename", ""), "document_title": c.get("document_title", ""), "page_number": (pages[0] if verified and pages else None), "page_verified": verified, "section": c.get("section_title") or c.get("section_number"), "supporting_excerpt": c.get("supporting_claim", "")})
    return {"session_id": sid, "message_id": result.get("message_id"), "answer": ar.get("answer", ""), "status": ar.get("status", "error"), "citations": citations, "clarification_question": result.get("clarification_question"), "limitations": result.get("limitations", []), "rewritten_question": result.get("rewritten_question"), "active_category": result.get("active_category"), "retrieval_mode": result.get("retrieval_mode", "hybrid"), "response_latency": result.get("total_latency", 0), "token_usage": result.get("token_usage")}


@router.get("/api/v1/sessions/{session_id}/history", dependencies=[Depends(session_token)])
def history(request: Request, session_id: str):
    try:
        messages = _manager(request).list_messages(session_id)
    except KeyError:
        raise HTTPException(404, detail={"error": "session_unavailable", "message": "Session unavailable or expired."})
    return {"session_id": session_id, "messages": [{"message_id": m.message_id, "role": m.role, "content": m.content, "timestamp": m.timestamp, "status": m.answer_status, "citations": m.citations} for m in messages]}


@router.delete("/api/v1/sessions/{session_id}", dependencies=[Depends(session_token)])
def delete_session(request: Request, session_id: str):
    _manager(request).delete_session(session_id)
    with _auth_lock:
        _auth.pop(session_id, None)
    return {"deleted": True}


@router.get("/api/v1/categories")
def categories():
    return {"categories": ["Credit Cards", "Fixed Deposits & Wealth Products", "KYC, Compliance & Security", "Payments, UPI & Refund Settlement", "Personal Loans", "Savings Accounts & Banking Operations"]}
