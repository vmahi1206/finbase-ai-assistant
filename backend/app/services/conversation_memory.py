"""Sliding-window conversation memory. Only sanitized user messages and prior
assistant text are retained for reference resolution; assistant text is never
used as financial evidence.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.schemas.conversation_schema import ConversationMessage, ConversationRole, ConversationSession


class ConversationMemory:
    def __init__(self, window_size: int = 6, token_budget: int = 1200, max_messages: int = 40):
        self.window_size = max(1, window_size)
        self.token_budget = max(100, token_budget)
        self.max_messages = max(1, max_messages)

    @staticmethod
    def estimate_tokens(text: str) -> int:
        return max(1, int(len(text.split()) * 1.33)) if text else 0

    def add(self, session: ConversationSession, message: ConversationMessage) -> None:
        if message.session_id != session.session_id:
            raise ValueError("message belongs to another session")
        session.messages.append(message)
        session.messages = session.messages[-self.max_messages :]
        session.updated_at = datetime.now(timezone.utc)

    def recent_messages(self, session: ConversationSession) -> List[ConversationMessage]:
        selected: List[ConversationMessage] = []
        used = 0
        for msg in reversed(session.messages[-self.window_size :]):
            cost = self.estimate_tokens(msg.content)
            if selected and used + cost > self.token_budget:
                break
            selected.append(msg)
            used += cost
        return list(reversed(selected))

    def history_for_prompt(self, session: ConversationSession) -> List[Dict[str, str]]:
        return [{"role": m.role.value, "content": m.content} for m in self.recent_messages(session)]

    def clear(self, session: ConversationSession) -> None:
        session.messages.clear()
        session.active_category = None
        session.active_product = None
        session.active_intent = None
        session.pending_clarification = None
        session.updated_at = datetime.now(timezone.utc)

    @staticmethod
    def message(role: ConversationRole, session_id: str, content: str, **kwargs: Any) -> ConversationMessage:
        return ConversationMessage(role=role, session_id=session_id, content=content, **kwargs)
