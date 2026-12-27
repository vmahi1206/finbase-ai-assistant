"""
Answer Schema for FinBase Customer Support Assistant

Defines structured answer schema for RAG pipeline outputs. Uses Pydantic
for validation and serialization.

Supported answer statuses:
- answered: Question fully answered from knowledge base
- partially_answered: Some parts answered, some not
- needs_clarification: Question is ambiguous, needs more information
- insufficient_evidence: Information not available in knowledge base
- out_of_scope: Question outside FinBase knowledge domain
- conflicting_evidence: Retrieved evidence contains conflicting information
- error: System error occurred
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, validator


class SourceCitation(BaseModel):
    """Represents a source citation for an answer."""

    source_id: str = Field(..., description="Source identifier (e.g., S1, S2)")
    source_filename: str = Field(..., description="Source PDF filename")
    document_title: str = Field(..., description="Document title")
    document_code: str = Field(..., description="Document code")
    category: str = Field(..., description="Financial category")
    page_start: Optional[int] = Field(None, description="Starting page number")
    page_end: Optional[int] = Field(None, description="Ending page number")
    source_pages: List[int] = Field(default_factory=list, description="List of page numbers")
    section_number: Optional[str] = Field(None, description="Section number")
    section_title: Optional[str] = Field(None, description="Section title")
    supporting_claim: str = Field(..., description="The specific claim supported by this source")


class AnswerResult(BaseModel):
    """Structured answer result from the RAG pipeline."""

    question: str = Field(..., description="Original customer question")
    status: str = Field(..., description="Answer status: answered, partially_answered, needs_clarification, insufficient_evidence, out_of_scope, conflicting_evidence, error")
    answer: str = Field(..., description="Generated answer text")
    citations: List[SourceCitation] = Field(default_factory=list, description="Source citations supporting the answer")
    clarification_question: Optional[str] = Field(None, description="Clarification question if ambiguous")
    limitations: List[str] = Field(default_factory=list, description="Limitations or caveats")
    retrieved_chunks_count: int = Field(default=0, description="Number of chunks retrieved")
    context_chunks_count: int = Field(default=0, description="Number of chunks used in context")
    retrieval_latency_seconds: float = Field(default=0.0, description="Retrieval latency in seconds")
    llm_latency_seconds: float = Field(default=0.0, description="LLM generation latency in seconds")
    total_latency_seconds: float = Field(default=0.0, description="Total processing latency in seconds")
    token_usage: Optional[Dict[str, Any]] = Field(None, description="Token usage information")
    retrieval_mode: str = Field(default="hybrid", description="Retrieval mode used")

    @validator("status")
    def validate_status(cls, v):
        """Validate answer status value."""
        valid_statuses = [
            "answered",
            "partially_answered",
            "needs_clarification",
            "insufficient_evidence",
            "out_of_scope",
            "conflicting_evidence",
            "error",
        ]
        if v not in valid_statuses:
            raise ValueError(f"Invalid status: {v}. Must be one of {valid_statuses}")
        return v


class RAGResponse(BaseModel):
    """Complete RAG response including answer and metadata."""

    question: str = Field(..., description="Original customer question")
    answer: AnswerResult = Field(..., description="Answer result")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")

    class Config:
        """Pydantic model configuration."""
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }


if __name__ == "__main__":
    # Quick test
    answer = AnswerResult(
        question="What is the fee for the synthetic example?",
        status="answered",
        answer="The synthetic example describes a service fee.",
        citations=[
            SourceCitation(
                source_id="S1",
                source_filename="synthetic-example.txt",
                document_title="Synthetic Example",
                document_code="EXAMPLE-1",
                category="Example",
                page_start=None,
                page_end=None,
                source_pages=[],
                section_number="Example",
                section_title="Synthetic Example",
                supporting_claim="Synthetic demonstration excerpt",
            ),
        ],
        clarification_question=None,
        limitations=["Information based on policy effective October 1, 2026"],
        retrieved_chunks_count=1,
        context_chunks_count=1,
        retrieval_latency_seconds=0.025,
        llm_latency_seconds=0.150,
        total_latency_seconds=0.175,
        token_usage={"input_tokens": 150, "output_tokens": 45, "total_tokens": 195},
        retrieval_mode="hybrid",
    )
    print(answer.json(indent=2))
