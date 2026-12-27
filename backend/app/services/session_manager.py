"""Thread-safe in-memory session storage. State is lost on process restart and
is not shared between multiple backend workers; use a shared store in production.
"""

from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Dict, List, Optional

from app.schemas.conversation_schema import ConversationMessage, ConversationSession


class SessionManager:
    def __init__(self, timeout_minutes: int = 30, max_sessions: int = 100, max_messages: int = 40):
        self.timeout = timedelta(minutes=max(1, timeout_minutes))
        self.max_sessions = max(1, max_sessions)
        self.max_messages = max(1, max_messages)
        self._sessions: Dict[str, ConversationSession] = {}
        self._lock = RLock()

    def create_session(self) -> ConversationSession:
        with self._lock:
            self.cleanup_expired()
            if len(self._sessions) >= self.max_sessions:
                oldest = min(self._sessions.values(), key=lambda s: s.updated_at)
                self._sessions.pop(oldest.session_id, None)
            session = ConversationSession()
            self._sessions[session.session_id] = session
            return session.model_copy(deep=True)

    def get_session(self, session_id: str) -> Optional[ConversationSession]:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if datetime.now(timezone.utc) - session.updated_at > self.timeout:
                self._sessions.pop(session_id, None)
                return None
            return session.model_copy(deep=True)

    def update_session(self, session: ConversationSession) -> None:
        with self._lock:
            if session.session_id not in self._sessions:
                raise KeyError("session not found or expired")
            session.updated_at = datetime.now(timezone.utc)
            session.messages = session.messages[-self.max_messages :]
            self._sessions[session.session_id] = session.model_copy(deep=True)

    def add_message(self, session_id: str, message: ConversationMessage) -> ConversationSession:
        with self._lock:
            session = self.get_session(session_id)
            if session is None:
                raise KeyError("session not found or expired")
            if message.session_id != session_id:
                raise ValueError("message session_id does not match target session")
            session.messages.append(message)
            self.update_session(session)
            return session

    def list_messages(self, session_id: str) -> List[ConversationMessage]:
        session = self.get_session(session_id)
        if session is None:
            raise KeyError("session not found or expired")
        return session.messages

    def clear_history(self, session_id: str) -> ConversationSession:
        session = self.get_session(session_id)
        if session is None:
            raise KeyError("session not found or expired")
        session.messages.clear()
        session.active_category = None
        session.active_product = None
        session.active_intent = None
        session.pending_clarification = None
        self.update_session(session)
        return session

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def cleanup_expired(self) -> int:
        with self._lock:
            now = datetime.now(timezone.utc)
            expired = [sid for sid, s in self._sessions.items() if now - s.updated_at > self.timeout]
            for sid in expired:
                del self._sessions[sid]
            return len(expired)

    def count(self) -> int:
        with self._lock:
            self.cleanup_expired()
            return len(self._sessions)
