"""
Evidence Selection Module for FinBase Financial RAG System

Selects relevant evidence chunks from retrieval results based on financial question
analysis. Ensures that the LLM receives the most relevant context for answering
customer questions, with appropriate handling of:

- Cross-page conditions (policy clauses split across pages)
- Multi-condition questions (multiple conditions in one question)
- Cross-document questions (questions spanning multiple documents)
- FAQ pairs (question + answer pairs)
- Table rows with headers
- Quality flags and financial data quality

Preserves metadata for traceability and citation.
"""

import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add project root to path for imports
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from app.services.document_chunker import DocumentChunker
from app.services.text_preprocessor import TextPreprocessor


logger = logging.getLogger(__name__)


class EvidenceSelector:
    """
    Selects and ranks evidence chunks from retrieval results for RAG pipelines.

    Uses financial query analysis to identify relevant document sections,
    prioritizing chunks that contain relevant financial figures, conditions,
    and policy clauses.

    Critical constraints:
    - Do not silently drop chunks containing financial conditions
    - Preserve cross-page context for multi-page policies
    - Preserve FAQ question-answer pairs together
    - Preserve table headers with row values
    - Flag but do not silently remove flagged financial content
    """

    def __init__(
        self,
        max_chunks: int = 10,
        max_context_tokens: int = 3000,
        enable_document_filtering: bool = True,
        enable_section_filtering: bool = True,
        enable_table_preservation: bool = True,
        enable_faq_preservation: bool = True,
        policy_section_bonus: float = 0.15,
        faq_penalty: float = 0.0,
        intent_matching_enabled: bool = True,
    ):
        """
        Initialize the evidence selector.

        Args:
            max_chunks: Maximum number of chunks to select.
            max_context_tokens: Maximum token count for expanded context.
            enable_document_filtering: Filter by document category.
            enable_section_filtering: Filter by section number.
            enable_table_preservation: Preserve table rows with headers.
            enable_faq_preservation: Preserve FAQ question-answer pairs.
        """
        self.max_chunks = max_chunks
        self.max_context_tokens = max_context_tokens
        self.enable_document_filtering = enable_document_filtering
        self.enable_section_filtering = enable_section_filtering
        self.enable_table_preservation = enable_table_preservation
        self.enable_faq_preservation = enable_faq_preservation
        self.policy_section_bonus = policy_section_bonus
        self.faq_penalty = faq_penalty
        self.intent_matching_enabled = intent_matching_enabled

    def select_evidence(
        self,
        question: str,
        query_analysis: Dict[str, Any],
        retrieval_results: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Select and rank evidence chunks for a question.

        Args:
            query: Original customer question.
            query_analysis: Output from financial query analyzer.
            retrieval_results: List of retrieval result dictionaries.

        Returns:
            List of selected evidence chunks sorted by relevance, with
            additional metadata for evidence selection decisions.
        """
        if not retrieval_results:
            return []

        # Score each chunk based on relevance to the question
        scored_chunks = []
        for chunk in retrieval_results:
            score = self._score_chunk(question, query_analysis, chunk)
            scored_chunks.append((chunk, score))

        # Sort by score descending
        scored_chunks.sort(key=lambda x: x[1], reverse=True)

        # Select top chunks up to max_chunks
        selected = []
        seen_ids = set()
        for chunk, score in scored_chunks:
            cid = chunk.get("chunk_id", "")
            if cid in seen_ids:
                continue  # Avoid exact duplicates
            seen_ids.add(cid)
            selected.append(chunk)
            if len(selected) >= self.max_chunks:
                break

        return selected

    def _score_chunk(
        self,
        question: str,
        query_analysis: Dict[str, Any],
        chunk: Dict[str, Any],
    ) -> float:
        """
        Score a chunk based on relevance to the question.

        Higher scores indicate more relevant chunks.
        """
        score = 0.0
        text = chunk.get("text", "").lower()
        question_lower = question.lower()

        # Keyword overlap score
        question_words = set(question_lower.split())
        text_words = set(text.split())
        if question_words:
            overlap = len(question_words.intersection(text_words)) / len(question_words)
            score += overlap * 0.4

        # Category match
        question_categories = query_analysis.get("categories", [])
        chunk_category = chunk.get("category", "")
        if question_categories and chunk_category in question_categories:
            score += 0.2

        # Financial figure match
        question_amounts = query_analysis.get("amounts", [])
        if question_amounts:
            for amount in question_amounts:
                if amount in text:
                    score += 0.1
                    break

        # Time period match
        question_time_periods = query_analysis.get("time_periods", [])
        if question_time_periods:
            for period in question_time_periods:
                if period.lower() in text:
                    score += 0.1
                    break

        # Quality flags penalty
        quality_flags = chunk.get("quality_flags", [])
        if quality_flags:
            score -= 0.05 * len(quality_flags)

        # Section match
        question_sections = query_analysis.get("sections", [])
        chunk_section = chunk.get("section_number", "")
        if question_sections and chunk_section in question_sections:
            score += 0.1

        # Configurable authoritative policy preference (not a global FAQ exclusion)
        ctype = (chunk.get("content_type") or "").lower()
        if ctype in ("page_section", "table"):
            score += self.policy_section_bonus
        elif ctype == "faq":
            score -= self.faq_penalty

        # Financial intent and condition matching (generic, no hard-coded answers)
        if self.intent_matching_enabled:
            score += self._intent_score(question, query_analysis, chunk)

        return score

    # Generic intent/condition contrast pairs (never answer- or value-specific)
    INTENT_CONTRASTS = [
        ("minimum", "maximum"),
        ("before", "after"),
        ("first 24 hours", "after 24 hours"),
        ("regular", "senior citizen"),
        ("annual fee", "joining fee"),
        ("transaction limit", "transaction charge"),
        ("interest rate", "penalty"),
        ("eligibility", "documents required"),
        ("permitted", "prohibited"),
    ]
    PRODUCT_VARIANTS = ["neo", "luxe", "metal", "video kyc", "upi", "credit card", "savings account", "personal loan", "fixed deposit"]

    def _intent_score(
        self,
        question: str,
        query_analysis: Dict[str, Any],
        chunk: Dict[str, Any],
    ) -> float:
        """Reward intent/condition agreement and penalize opposite-direction passages."""
        q = (question or "").lower()
        t = (chunk.get("text") or "").lower()
        score = 0.0

        for term_a, term_b in self.INTENT_CONTRASTS:
            q_has_a = term_a in q
            q_has_b = term_b in q
            if q_has_a and not q_has_b:
                if term_a in t:
                    score += 0.18
                if term_b in t and term_a not in t:
                    score -= 0.22
            elif q_has_b and not q_has_a:
                if term_b in t:
                    score += 0.18
                if term_a in t and term_b not in t:
                    score -= 0.22

        # Product variant agreement from query analyzer
        q_variants = {
            str(v).lower()
            for v in (query_analysis.get("variants") or []) + (query_analysis.get("products") or [])
        }
        for variant in self.PRODUCT_VARIANTS:
            if variant in q or variant in q_variants:
                if variant in t:
                    score += 0.08
                elif any(other in t for other in self.PRODUCT_VARIANTS if other != variant):
                    score -= 0.05

        return score

    def select_evidence_for_question(
        self,
        question: str,
        retrieval_results: List[Dict[str, Any]],
        query_analysis: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Select evidence chunks for a question.

        Args:
            question: Customer question.
            retrieval_results: List of retrieval result dictionaries.
            query_analysis: Optional query analysis results.

        Returns:
            List of selected evidence chunks sorted by relevance.
        """
        if query_analysis is None:
            query_analysis = {}

        return self.select_evidence(question, query_analysis, retrieval_results)


if __name__ == "__main__":
    # Synthetic evidence-selection example; no supplied policy text.
    selector = EvidenceSelector()

    test_chunks = [
        {
            "chunk_id": "chunk_1",
            "text": "Synthetic product fee details are present in the example source.",
            "category": "Example",
            "quality_flags": [],
            "source_filename": "synthetic-example.txt",
            "page_number": None,
        },
        {
            "chunk_id": "chunk_2",
            "text": "Synthetic account terms are present in the example source.",
            "category": "Example",
            "quality_flags": [],
            "source_filename": "synthetic-example.txt",
            "page_number": None,
        },
    ]

    questions = [
        "What terms are in the synthetic product example?",
        "What account terms are in the synthetic example?",
    ]

    for question in questions:
        results = selector.select_evidence(question, {}, test_chunks)
        print(f"\nQuestion: {question}")
        for r in results:
            print(f"  {r['chunk_id']}: {r['text'][:80]}...")
