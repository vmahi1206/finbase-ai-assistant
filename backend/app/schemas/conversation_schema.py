"""Pydantic models for sanitized conversational RAG state."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


class ConversationRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"


class ConversationMessage(BaseModel):
    message_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    role: ConversationRole
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    answer_status: Optional[str] = None
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    # These fields contain sanitized text only. Credentials are never retained.
    original_question: Optional[str] = None
    rewritten_question: Optional[str] = None

    @field_validator("timestamp")
    @classmethod
    def timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        return value


class ConversationSession(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    messages: List[ConversationMessage] = Field(default_factory=list)
    active_category: Optional[str] = None
    active_product: Optional[str] = None
    active_intent: Optional[str] = None
    pending_clarification: Optional[Dict[str, Any]] = None

    @field_validator("created_at", "updated_at")
    @classmethod
    def timestamps_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamps must be timezone-aware")
        return value


class ConversationRequest(BaseModel):
    question: str = Field(min_length=1, max_length=10000)
    session_id: Optional[str] = None


class ConversationResponse(BaseModel):
    session_id: str
    message_id: str
    original_question: str
    rewritten_question: str
    answer: str
    status: str
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    clarification_question: Optional[str] = None
    limitations: List[str] = Field(default_factory=list)
    active_category: Optional[str] = None
    retrieval_mode: str = "hybrid"
    rewrite_method: str = "none"
    rewrite_latency: float = 0.0
    retrieval_latency: float = 0.0
    llm_latency: float = 0.0
    validation_latency: float = 0.0
    total_latency: float = 0.0
    token_usage: Optional[Dict[str, Any]] = None
