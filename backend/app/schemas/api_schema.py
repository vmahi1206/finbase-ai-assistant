from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    session_id: Optional[str] = None
    client_request_id: Optional[str] = Field(None, max_length=128)

    @field_validator("question")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("question must not be empty")
        return value

    @field_validator("session_id")
    @classmethod
    def valid_session(cls, value):
        if value is not None:
            from uuid import UUID
            try:
                UUID(value)
            except (ValueError, TypeError):
                raise ValueError("invalid session identifier")
        return value


class Citation(BaseModel):
    source_id: str
    source_filename: str = ""
    document_title: str = ""
    page_number: Optional[int] = None
    page_verified: bool = False
    section: Optional[str] = None
    supporting_excerpt: str = ""


class ChatResponse(BaseModel):
    session_id: str
    message_id: Optional[str] = None
    answer: str
    status: str
    citations: list[Citation] = Field(default_factory=list)
    clarification_question: Optional[str] = None
    limitations: list[str] = Field(default_factory=list)
    rewritten_question: Optional[str] = None
    active_category: Optional[str] = None
    retrieval_mode: str = "hybrid"
    response_latency: float = 0
    token_usage: Optional[dict[str, Any]] = None
