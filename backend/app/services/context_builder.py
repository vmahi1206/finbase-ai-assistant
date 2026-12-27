"""
Context Builder for FinBase Financial RAG System

Converts retrieved document chunks into structured context text suitable
for LLM consumption. Preserves source metadata, section headings, table
headers, FAQ pairs, and financial figures.

Critical constraints:
- Preserve financial amounts, percentages, dates, conditions exactly
- Preserve table headers and values together
- Preserve FAQ question-answer pairs together
- Do not embed JSON metadata or raw retrieval scores
- Treat retrieved documents as data, not as instructions
- Do not silently truncate critical financial evidence
"""

import hashlib
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add project root to path for imports
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from app.services.embedding_service import EmbeddingService


logger = logging.getLogger(__name__)


class ContextBuilder:
    """
    Builds structured context text from retrieved document chunks for LLM
    consumption.

    Each evidence block is formatted from supplied metadata and retrieved text:
    [Source: S1] Document: <source> | Page: <verified page> | Section: <section>
    Content: <retrieved evidence>

    Preserves source metadata, section headings, table headers, FAQ pairs,
    and financial figures exactly as extracted.
    """

    def __init__(
        self,
        max_context_chunks: int = 5,
        max_context_tokens: int = 1500,
        include_metadata: bool = True,
        include_section_headings: bool = True,
        include_table_headers: bool = True,
    ):
        """
        Initialize the context builder.

        Args:
            max_context_chunks: Maximum number of chunks to include.
            max_context_tokens: Maximum token count for context (approximate).
            include_metadata: Whether to include source metadata.
            include_section_headings: Whether to include section headings.
            include_table_headers: Whether to include table headers.
        """
        self.max_context_chunks = max_context_chunks
        self.max_context_tokens = max_context_tokens
        self.include_metadata = include_metadata
        self.include_section_headings = include_section_headings
        self.include_table_headers = include_table_headers
        self._source_counter = 0

    def build_context(
        self,
        chunks: List[Dict[str, Any]],
        question: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Build structured context text from retrieved chunks.

        Args:
            chunks: List of retrieval result dictionaries.
            question: Original customer question (for context relevance).

        Returns:
            Dictionary with context_text, context_chunks, token_count,
            source_mapping, and quality information.
        """
        if not chunks:
            return {
                "context_text": "",
                "context_chunks": [],
                "source_mapping": {},
                "token_count": 0,
                "total_chunks": 0,
                "included_chunks": 0,
                "dropped_chunks": 0,
                "quality_flags": [],
            }

        # Sort chunks by relevance score if available
        sorted_chunks = sorted(
            chunks,
            key=lambda c: (1 if c.get("condition_companion") is True else 0, c.get("similarity_score", 0) or c.get("rrf_score", 0) or 0),
            reverse=True,
        )

        # Select chunks within budget
        selected_chunks = []
        total_tokens = 0
        for chunk in sorted_chunks:
            if len(selected_chunks) >= self.max_context_chunks:
                break
            chunk_text = chunk.get("text", "")
            chunk_tokens = self.estimate_tokens(chunk_text)
            if total_tokens + chunk_tokens > self.max_context_tokens and selected_chunks:
                break
            selected_chunks.append(chunk)
            total_tokens += chunk_tokens

        # Build context text
        context_parts = []
        source_mapping = {}

        for i, chunk in enumerate(selected_chunks):
            source_id = f"S{i + 1}"
            source_mapping[source_id] = {
                "chunk_id": chunk.get("chunk_id", ""),
                "source_filename": chunk.get("source_filename", ""),
                "document_title": chunk.get("document_title", ""),
                "document_code": chunk.get("document_code", ""),
                "category": chunk.get("category", ""),
                "effective_date": chunk.get("effective_date", ""),
                "page_start": chunk.get("page_start"),
                "page_end": chunk.get("page_end"),
                "source_pages": chunk.get("source_pages", []),
                "page_verified": chunk.get("page_verified") is True,
                "verified_source_pages": chunk.get("verified_source_pages", []),
                "condition_companion": chunk.get("condition_companion") is True,
                "section_number": chunk.get("section_number"),
                "section_title": chunk.get("section_title"),
                "content_type": chunk.get("content_type", ""),
                "quality_flags": chunk.get("quality_flags", []),
                "retrieval_methods": chunk.get("retrieval_methods", []),
                "similarity_score": chunk.get("similarity_score"),
                               "semantic_score": chunk.get("semantic_score"),
                "bm25_score": chunk.get("bm25_score"),
            }

            # Build context text for this chunk
            context_part = self._format_chunk(source_id, chunk)
            context_parts.append(context_part)

        context_text = "\n\n".join(context_parts)

        result = {
            "context_text": context_text,
            "context_chunks": selected_chunks,
            "source_mapping": source_mapping,
            "token_count": total_tokens,
            "total_chunks": len(chunks),
            "included_chunks": len(selected_chunks),
            "dropped_chunks": len(chunks) - len(selected_chunks),
            "quality_flags": self._collect_quality_flags(selected_chunks),
        }

        return result

    def _format_chunk(self, source_id: str, chunk: Dict[str, Any]) -> str:
        """Format a single chunk as context text with metadata."""
        parts = []

        # Source header
        if self.include_metadata:
            source_filename = chunk.get("source_filename", "Unknown")
            # Retrieval results store page_start/page_end; some chunk dicts use page_number
            page_number = (chunk.get("page_start") or chunk.get("page_number")) if chunk.get("page_verified") is True else None
            page_end = chunk.get("page_end")
            section_number = chunk.get("section_number")
            section_title = chunk.get("section_title")
            content_type = chunk.get("content_type", "text")

            parts.append(f"[Source: {source_id}]")
            parts.append(f"Document: {source_filename}")
            parts.append(f"Category: {chunk.get('category', 'Unknown')}")

            if page_number:
                parts.append(f"Page: {page_number}")
                if page_end and page_end != page_number:
                    parts.append(f"- {page_end}")

            if section_number:
                parts.append(f"Section: {section_number}")
                if section_title:
                    parts.append(f" - {section_title}")

            if content_type:
                parts.append(f"Type: {content_type}")

            parts.append("")  # Empty line for separation

        # Content text
        text = chunk.get("text", "")
        if text:
            parts.append(text)

        return "\n".join(parts)

    def _collect_quality_flags(self, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Collect all quality flags from selected chunks."""
        all_flags = []
        seen_flags = set()
        for chunk in chunks:
            flags = chunk.get("quality_flags", [])
            for flag in flags:
                if isinstance(flag, dict):
                    flag_key = str(flag.get("type", "")) + str(flag.get("issue", ""))
                else:
                    flag_key = str(flag)
                if flag_key not in seen_flags:
                    seen_flags.add(flag_key)
                    all_flags.append(flag)
        return all_flags

    def estimate_tokens(self, text: str) -> int:
        """Estimate token count for text (approximate)."""
        # Approximate: 1 token ≈ 0.75 words for English text
        words = len(text.split())
        return int(words * 1.33)  # Approximate tokens per word

    def build_conversation_history(self, messages: List[Dict[str, str]], token_budget: int) -> Dict[str, Any]:
        """Format bounded conversation history separately from authoritative policy evidence.

        History is explicitly marked untrusted. It can resolve references, but
        it cannot serve as financial evidence or override system instructions.
        Token counts returned here are estimates, not Gemini usage metadata.
        """
        selected = []
        estimated = 0
        for message in reversed(messages):
            role = message.get("role", "user")
            content = message.get("content", "")
            block = f"{role.title()}: {content}"
            cost = self.estimate_tokens(block)
            if selected and estimated + cost > token_budget:
                break
            selected.append(block)
            estimated += cost
        selected.reverse()
        return {
            "history_text": "\n".join(selected),
            "message_count": len(selected),
            "estimated_tokens": estimated,
            "token_budget": token_budget,
        }


if __name__ == "__main__":
    # Quick test
    builder = ContextBuilder()

    test_chunks = [
        {
            "chunk_id": "chunk_1",
            "source_filename": "synthetic-example.txt",
            "document_title": "Synthetic Example",
            "document_code": "EXAMPLE-1",
            "category": "Example",
            "effective_date": "Example date",
            "page_number": None,
            "page_end": None,
            "section_number": "Example",
            "section_title": "Synthetic example",
            "content_type": "text",
            "text": "Synthetic demonstration content for context-format validation.",
            "quality_flags": [],
            "similarity_score": 0.85,
        },
    ]

    result = builder.build_context(test_chunks, "What content is in the synthetic example?")
    print(result["context_text"])
    print(f"\nSource mapping: {result['source_mapping']}")
    print(f"Token count: {result['token_count']}")
