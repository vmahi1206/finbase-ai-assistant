"""
Context Expander for FinBase Financial RAG System

Expands retrieved chunks with related context from the same document section,
adjacent chunks, cross-page continuations, and related policy clauses.

Uses source metadata (source_filename, page_number, section_number, section_title)
to find related chunks without cross-document contamination.
"""

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


logger = logging.getLogger(__name__)


class ContextExpander:
    """
    Context expander for FinBase financial RAG system.

    Expands retrieved chunks with related context from:
    - Same section (other chunks from same source + section)
    - Adjacent pages (same source, adjacent page numbers)
    - Related sections (same source, related section numbers)
    - Cross-page continuations (same document, consecutive pages)

    Does not expand across unrelated financial sections or documents.
    """

    def __init__(
        self,
        max_context_chunks: int = 5,
        max_context_tokens: int = 1500,
        expand_same_section: bool = True,
        expand_adjacent_pages: bool = True,
        expand_related_sections: bool = True,
    ):
        """
        Initialize the context expander.

        Args:
            max_context_chunks: Maximum number of expanded chunks to add.
            max_context_tokens: Maximum total token count for expanded context.
            expand_same_section: Whether to expand with same-section chunks.
            expand_adjacent_pages: Whether to expand with adjacent page chunks.
            expand_related_sections: Whether to expand with related section chunks.
        """
        self.max_context_chunks = max_context_chunks
        self.max_context_tokens = max_context_tokens
        self.expand_same_section = expand_same_section
        self.expand_adjacent_pages = expand_adjacent_pages
        self.expand_related_sections = expand_related_sections

    def expand(
        self,
        results: List[Dict[str, Any]],
        all_chunks: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Expand retrieved results with related context.

        Args:
            results: List of primary retrieval results.
            all_chunks: List of all available chunks (from vector store).

        Returns:
            List of expanded result dictionaries. Each result may include
            an 'expanded_context' field with additional related chunks.
        """
        if not results or not all_chunks:
            return results

        # Build lookup by chunk_id
        chunks_by_id: Dict[str, Dict[str, Any]] = {}
        for chunk in all_chunks:
            cid = chunk.get("chunk_id", "")
            if cid:
                chunks_by_id[cid] = chunk

        # Build index by source_filename + page_number for adjacent page lookup
        chunks_by_source_page: Dict[str, Dict[int, Dict[str, Any]]] = {}
        for chunk in all_chunks:
            source = chunk.get("source_filename", "")
            page = chunk.get("page_number")
            if source and page is not None:
                if source not in chunks_by_source_page:
                    chunks_by_source_page[source] = {}
                chunks_by_source_page[source][int(page)] = chunk

        # Build index by source_filename + section_number for same-section lookup
        chunks_by_source_section: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        for chunk in all_chunks:
            source = chunk.get("source_filename", "")
            section = chunk.get("section_number", "")
            if source and section:
                if source not in chunks_by_source_section:
                    chunks_by_source_section[source] = {}
                if section not in chunks_by_source_section[source]:
                    chunks_by_source_section[source][section] = []
                chunks_by_source_section[source][section].append(chunk)

        expanded_results: List[Dict[str, Any]] = []

        for result in results:
            expanded_result = dict(result)
            expanded_chunks: List[Dict[str, Any]] = []
            expanded_token_count = 0

            source = result.get("source_filename", "")
            page = result.get("page_number")
            section = result.get("section_number", "")
            result_text = result.get("text", "")
            result_tokens = len(result_text.split())

            # Collect candidate expanded chunks
            candidate_chunks: List[Dict[str, Any]] = []

            # 1. Same section chunks (same source + section, different page)
            if self.expand_same_section and source and section:
                section_chunks = chunks_by_source_section.get(source, {}).get(section, [])
                for chunk in section_chunks:
                    if chunk.get("chunk_id") != result.get("chunk_id"):
                        candidate_chunks.append(chunk)

            # 2. Adjacent pages (same source, page +/- 1)
            if self.expand_adjacent_pages and source and page is not None:
                page_int = int(page)
                for offset in [-1, 1]:
                    adj_page = page_int + offset
                    if source in chunks_by_source_page and adj_page in chunks_by_source_page[source]:
                        adj_chunk = chunks_by_source_page[source][adj_page]
                        if chunk.get("chunk_id") != result.get("chunk_id"):
                            candidate_chunks.append(adj_chunk)

            # 3. Related sections (same source, related section number)
            if self.expand_related_sections and source and section:
                # Try to find sections with nearby numbers
                section_num = self._extract_section_number(section)
                if section_num is not None:
                    for offset in [-1, 1]:
                        related_num = section_num + offset
                        related_section = f"Section {related_num}" if not section.startswith("Section") else f"Section {related_num}"
                        if source in chunks_by_source_section and related_section in chunks_by_source_section[source]:
                            for chunk in chunks_by_source_section[source][related_section]:
                                if chunk.get("chunk_id") != result.get("chunk_id"):
                                    candidate_chunks.append(chunk)

            # Filter and rank candidate chunks
            seen_ids: Set[str] = {result.get("chunk_id", "")}
            for candidate in candidate_chunks:
                cid = candidate.get("chunk_id", "")
                if cid in seen_ids:
                    continue
                seen_ids.add(cid)

                candidate_text = candidate.get("text", "")
                candidate_tokens = len(candidate_text.split())

                # Check token budget
                if expanded_token_count + candidate_tokens > self.max_context_tokens:
                    continue

                # Check max context chunks
                if len(expanded_chunks) >= self.max_context_chunks:
                    break

                expanded_chunks.append(candidate)
                expanded_token_count += candidate_tokens

            expanded_result["expanded_context"] = expanded_chunks
            expanded_result["expanded_context_count"] = len(expanded_chunks)
            expanded_result["expanded_token_count"] = expanded_token_count

            expanded_results.append(expanded_result)

        return expanded_results

    def _extract_section_number(self, section_str: str) -> Optional[int]:
        """Extract section number from section string like 'Section 4.2' or '4.2'."""
        if not section_str:
            return None
        match = re.search(r"(\d+(?:\.\d+)?)", section_str)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                return None
        return None


if __name__ == "__main__":
    # Synthetic expansion example only; no supplied policy text.
    all_chunks = [
        {
            "chunk_id": "chunk_1",
            "source_filename": "synthetic-example.txt",
            "page_number": 1,
            "section_number": "Example",
            "section_title": "Synthetic Example",
            "text": "A synthetic service term is relevant before the demonstration period ends.",
            "content_type": "text",
        },
        {
            "chunk_id": "chunk_2",
            "source_filename": "synthetic-example.txt",
            "page_number": 1,
            "section_number": "Example",
            "section_title": "Synthetic Example",
            "text": "This example term applies only before the demonstration period ends.",
            "content_type": "text",
        },
        {
            "chunk_id": "chunk_3",
            "source_filename": "synthetic-example.txt",
            "page_number": 2,
            "section_number": "Example 2",
            "section_title": "Synthetic Example",
            "text": "A second example condition may apply after a different period.",
            "content_type": "text",
        },
    ]

    expander = ContextExpander()
    results = [all_chunks[0]]
    expanded = expander.expand(results, all_chunks)

    for r in expanded:
        print(f"Query: {r['text'][:60]}...")
        print(f"Expanded chunks: {r['expanded_context_count']}")
        for ec in r["expanded_context"]:
            print(f"  - {ec['chunk_id']}: {ec['text'][:60]}...")
