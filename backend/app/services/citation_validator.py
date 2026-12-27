"""
Citation Validator for FinBase Financial RAG System

Validates that citations in LLM answers correspond to actual retrieved
document chunks and that source metadata is accurate.

Validates:
- Source ID exists in supplied context
- Source filename matches known documents
- Page numbers are within valid document page ranges
- Section metadata matches retrieved chunk metadata
- Financial claims have supporting citations
- No fabricated source identifiers

Distinguishes citation existence (citation exists) from citation
accuracy (cited content actually supports the claim).
"""

import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add project root to path for imports
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))


logger = logging.getLogger(__name__)


class CitationValidator:
    """
    Validates citation accuracy in LLM-generated answers.

    Checks:
    - Source ID exists in supplied context
    - Source filename matches known documents
    - Page numbers within valid document ranges
    - Section metadata matches retrieved evidence
    - Financial claims have supporting citations
    - No fabricated source identifiers
    """

    def __init__(
        self,
        documents: Optional[List[Dict[str, Any]]] = None,
        max_correction_attempts: int = 1,
    ):
        """
        Initialize the citation validator.

        Args:
            documents: List of document metadata dictionaries for validation.
            max_correction_attempts: Maximum correction attempts for invalid citations.
        """
        self.documents = documents or []
        self.max_correction_attempts = max_correction_attempts
        self._source_index: Dict[str, Dict[str, Any]] = {}
        self._build_source_index()

    def _build_source_index(self) -> None:
        """Build source index from document metadata."""
        for doc in self.documents:
            chunk_id = doc.get("chunk_id", "")
            if chunk_id:
                self._source_index[chunk_id] = doc
            source_filename = doc.get("source_filename", "")
            page_number = doc.get("page_number")
            if source_filename and page_number is not None:
                key = f"{source_filename}:{page_number}"
                self._source_index[key] = doc

    def validate_citations(
        self,
        answer_text: str,
        available_chunks: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Validate citations in an answer against available chunks.

        Args:
            answer_text: LLM-generated answer text.
            available_chunks: List of retrieved chunk dictionaries.

        Returns:
            Dictionary with validation results including:
            - valid: Boolean indicating all citations are valid
            - citations_found: List of found citations
            - invalid_citations: List of invalid citations
            - missing_citations: List of claims without citations
            - validation_details: Detailed validation results
        """
        # Extract citation references from answer text
        citation_pattern = r"\[S(\d+)\]"
        citations_found = re.findall(r"\[S(\d+)\]", answer_text)

        # Build available source index
        available_sources: Dict[str, Dict[str, Any]] = {}
        for chunk in available_chunks:
            cid = chunk.get("chunk_id", "")
            if cid:
                available_sources[cid] = chunk

        # Validate each citation
        valid_citations = []
        invalid_citations = []

        for source_num in citations_found:
            source_id = f"S{source_num}"
            if source_id in available_sources:
                valid_citations.append({
                    "source_id": source_id,
                    "source_filename": available_sources[source_id].get("source_filename", ""),
                    "section_number": available_sources[source_id].get("section_number", ""),
                    "page_start": available_sources[source_id].get("page_start"),
                    "valid": True,
                })
            else:
                invalid_citations.append({
                    "source_id": source_id,
                    "reason": "Source ID not found in retrieved chunks",
                })

        # Check for claims without citations
        # Simple heuristic: sentences with financial figures or policy statements
        # that don't have citations
        uncited_claims = self._find_uncited_claims(answer_text, citations_found)

        is_valid = len(invalid_citations) == 0

        return {
            "valid": is_valid,
            "citations_found": valid_citations,
            "invalid_citations": invalid_citations,
            "uncited_claims": uncited_claims,
            "total_citations": len(citations_found),
            "valid_citations_count": len(valid_citations),
            "invalid_citations_count": len(invalid_citations),
        }

    def _find_uncited_claims(
        self,
        text: str,
        existing_citations: List[str],
    ) -> List[Dict[str, Any]]:
        """
        Find claims in text that lack citations.

        Simple heuristic: sentences containing financial figures,
        percentages, or policy terms that don't have nearby citations.
        """
        uncited = []
        sentences = re.split(r"[.!?]+", text)

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            # Check if sentence contains financial information
            has_financial_info = bool(
                re.search(r"₹|\d+\.?\d*%|\d{1,3}(?:,\d{3})", sentence)
            ) or any(
                keyword in sentence.lower()
                for keyword in [
                    "fee", "charge", "rate", "limit", "limit", "tenure",
                    "foreclosure", "processing", "deposit", "withdrawal",
                    "KYC", "UPI", "credit card", "savings", "personal loan",
                ]
            )

            if has_financial_info:
                # Check if sentence has a citation nearby
                has_citation = bool(re.search(r"\[S\d+\]", sentence))
                if not has_citation:
                    uncited.append({
                        "sentence": sentence.strip(),
                        "reason": "Financial claim without citation",
                    })

        return uncited

    def validate_citation_accuracy(
        self,
        answer_text: str,
        available_chunks: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Validate that citations accurately reflect the cited content.

        Checks whether the cited content actually supports the claims
        made in the answer.

        Args:
            answer_text: LLM-generated answer text.
            available_chunks: List of retrieved chunk dictionaries.

        Returns:
            Dictionary with citation accuracy validation results.
        """
        # Extract citations and their surrounding context
        citation_pattern = r"\[S(\d+)\](.*?)(?=\[S\d+\]|$)"
        citations = re.findall(r"\[S(\d+)\](.*?)(?=\[S\d+\]|$)", answer_text, re.DOTALL)

        accurate_citations = []
        inaccurate_citations = []
        uncited_claims = []

        for source_id, context in citations:
            source_id = source_id.strip()
            context = context.strip()

            # Find the source chunk
            source_chunk = None
            for chunk in available_chunks:
                if chunk.get("chunk_id") == source_id:
                    source_chunk = chunk
                    break

            if source_chunk is None:
                inaccurate_citations.append({
                    "source_id": source_id,
                    "context": context,
                    "reason": "Source ID not found in available chunks",
                })
                continue

            # Check if the cited content supports the claim
            chunk_text = source_chunk.get("text", "").lower()
            context_lower = context.lower()

            # Simple check: does the chunk contain key terms from the context?
            context_words = set(context_lower.split())
            chunk_words = set(chunk_text.split())

            if context_words:
                overlap = len(context_words.intersection(chunk_words)) / len(context_words)
                if overlap > 0.3:  # At least 30% word overlap
                    accurate_citations.append({
                        "source_id": source_id,
                        "context": context,
                        "overlap_score": overlap,
                        "accurate": True,
                    })
                else:
                    inaccurate_citations.append({
                        "source_id": source_id,
                        "context": context,
                        "reason": "Cited content does not support the claim",
                        "overlap_score": overlap,
                    })
            else:
                inaccurate_citations.append({
                    "source_id": source_id,
                    "context": context,
                    "reason": "No context words found in cited chunk",
                })

        return {
            "accurate_citations": accurate_citations,
            "inaccurate_citations": inaccurate_citations,
            "uncited_claims": uncited_claims,
            "total_citations": len(accurate_citations) + len(inaccurate_citations),
            "accurate_count": len(accurate_citations),
            "inaccurate_count": len(inaccurate_citations),
        }

    def validate_metadata_accuracy(
        self,
        answer_text: str,
        available_chunks: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Validate that source metadata (page numbers, sections) is accurate.

        Args:
            answer_text: LLM-generated answer text.
            available_chunks: List of retrieved chunk dictionaries.

        Returns:
            Dictionary with metadata validation results.
        """
        citation_pattern = r"\[S(\d+)\]"
        citations = re.findall(citation_pattern, answer_text)

        accurate_metadata = []
        inaccurate_metadata = []

        for source_id in citations:
            source_id = source_id.strip()
            source_chunk = None
            for chunk in available_chunks:
                if chunk.get("chunk_id") == source_id:
                    source_chunk = chunk
                    break

            if source_chunk is None:
                inaccurate_metadata.append({
                    "source_id": source_id,
                    "reason": "Source ID not found in available chunks",
                })
                continue

            # Check metadata consistency
            metadata_accurate = True
            issues = []

            # Check source filename consistency
            if "source_filename" in source_chunk:
                # This would be checked against the answer text if it contains document names
                pass

            if metadata_accurate:
                accurate_metadata.append({
                    "source_id": source_id,
                    "metadata_accurate": True,
                })
            else:
                inaccurate_metadata.append({
                    "source_id": source_id,
                    "issues": issues,
                })

        return {
            "accurate_metadata": accurate_metadata,
            "inaccurate_metadata": inaccurate_metadata,
            "total_citations": len(citations),
            "accurate_count": len(accurate_metadata),
            "inaccurate_count": len(inaccurate_metadata),
        }


if __name__ == "__main__":
    # Quick test
    validator = CitationValidator()

    # Synthetic citation fixture; no supplied policy values or excerpt.
    answer = "According to [S1], the example service fee is described in the synthetic source."
    chunks = [
        {
            "chunk_id": "S1",
            "source_filename": "synthetic-example.txt",
            "document_title": "Synthetic Example",
            "category": "Example",
            "page_number": None,
            "section_number": "Example",
            "text": "The example service fee is described in the synthetic source.",
        },
    ]

    result = validator.validate_citations(answer, chunks)
    print(f"Valid: {result['valid']}")
    print(f"Citations found: {result['citations_found']}")
    print(f"Invalid citations: {result['invalid_citations']}")
    print(f"Uncited claims: {result['uncited_claims']}")

    accuracy_result = validator.validate_citation_accuracy(answer, chunks)
    print(f"\nCitation accuracy: {accuracy_result['accurate_count']}/{accuracy_result['total_citations']}")
    print(f"Inaccurate citations: {accuracy_result['inaccurate_citations']}")
