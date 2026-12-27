"""
Document Chunker for FinBase Financial Knowledge Base

Implements section-aware recursive chunking for financial PDF documents.
Uses langchain-text-splitters RecursiveCharacterTextSplitter with financial
document-specific separators and post-processing to preserve data integrity.

DO NOT generate embeddings. DO NOT create vector database. This module only
produces retrieval-ready text chunks with full metadata.

Designed for Python 3.11 with langchain-text-splitters 1.2.0.
"""

import re
import hashlib
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict

from langchain_text_splitters import RecursiveCharacterTextSplitter


# Default configuration
DEFAULT_CHUNK_SIZE = 700
DEFAULT_CHUNK_OVERLAP = 100

# Financial document section-aware separators (ordered by priority)
# These separators prefer splitting at structural boundaries first
SECTION_AWARE_SEPARATORS = [
    "\n\nSection ",      # Main section boundary
    "\n\nClause ",       # Policy clause boundary
    "\n\nPart ",         # Part boundary
    "\n\nQ",             # FAQ question boundary
    "\n\n",              # Paragraph boundary
    "\n",                # Line boundary
    ". ",                # Sentence boundary
    ", ",                # Clause boundary within sentence
    " ",                 # Word boundary
    "",                  # Character boundary (last resort)
]

# Patterns to avoid splitting within
FINANCIAL_PATTERNS = [
    r"₹\s?[\d,]+(?:\.\d+)?",        # Currency amounts: ₹1,00,000
    r"[\d]+\.?\d*\s?%",             # Percentages: 3.50%, 18%
    r"\d{1,2}/\d{1,2}/\d{4}",       # Dates: 01/10/2026
    r"\d{1,2}-\d{1,2}-\d{4}",       # Dates: 01-10-2026
    r"T\+\d+\s?(?:business\s?)?days?",  # Generic T-plus-N business-day duration
    r"\d{1,2}\s?(?:months?|years?)", # Tenures: 24 months, 1 year
    r"[\d,]+\s?(?:lakh|Lakh|LAKH)", # Indian numbering: 1 lakh
    r"GST\s?\d+%",                   # GST: GST 18%
    r"p\.?a\.?",                     # Per annum: p.a.
    r"p\.?m\.?",                     # Per month: p.m.
]


def is_financial_token_boundary(text: str, position: int) -> bool:
    """Check if splitting at position would break a financial value.

    Returns True if the position falls within a financial pattern
    (currency, percentage, date, etc.) and should not be split.
    """
    # Check surrounding context (within 20 chars)
    start = max(0, position - 20)
    end = min(len(text), position + 20)
    context = text[start:end]

    for pattern in FINANCIAL_PATTERNS:
        for match in re.finditer(pattern, context):
            match_start = start + match.start()
            match_end = start + match.end()
            if match_start <= position <= match_end:
                return True
    return False


def compute_chunk_id(
    source_filename: str,
    page_number: int,
    section_number: Optional[str],
    chunk_index: int,
    text: str,
) -> str:
    """Generate a deterministic chunk ID using stable identifiers.

    Uses SHA-256 of source filename, page, section, chunk index,
    and content hash for deterministic, unique IDs.
    """
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    section_part = section_number if section_number else "nosect"
    raw = f"{source_filename}_p{page_number}_s{section_part}_c{chunk_index}_{content_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def split_text_with_financial_awareness(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    separators: Optional[List[str]] = None,
) -> List[str]:
    """Split text into chunks using section-aware recursive splitting.

    Uses RecursiveCharacterTextSplitter with financial-document separators,
    then post-processes to ensure financial values aren't split across chunks.

    Args:
        text: The text to split.
        chunk_size: Target chunk size in characters.
        chunk_overlap: Overlap between chunks in characters.
        separators: Custom separator list (uses financial defaults if None).

    Returns:
        List of text chunks.
    """
    if separators is None:
        separators = SECTION_AWARE_SEPARATORS

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=separators,
        is_separator_regex=False,
    )

    raw_chunks = splitter.split_text(text)

    # Post-process: merge chunks that split financial values
    # This is a conservative merge - only if a chunk boundary falls
    # within a financial pattern
    final_chunks = []
    i = 0
    while i < len(raw_chunks):
        current = raw_chunks[i]
        # Check if this chunk ends mid-financial-pattern
        # and the next chunk continues it
        if i + 1 < len(raw_chunks):
            next_chunk = raw_chunks[i + 1]
            combined = current + next_chunk
            # Only merge if combined is still reasonable (< 2x chunk_size)
            if len(combined) <= chunk_size * 2:
                # Check if boundary splits a financial pattern
                boundary_pos = len(current)
                if is_financial_token_boundary(combined, boundary_pos):
                    current = combined
                    i += 2  # Skip the next chunk since we merged it
                    final_chunks.append(current)
                    continue
        final_chunks.append(current)
        i += 1

    return final_chunks


class DocumentChunker:
    """Section-aware document chunker for FinBase financial knowledge base."""

    def __init__(
        self,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.oversized_chunks: List[Dict[str, Any]] = []

    def chunk_page_section(
        self,
        block: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Chunk a single page-level document block.

        Args:
            block: A structured document record with text and metadata.

        Returns:
            List of chunk dicts with full metadata.
        """
        text = block.get("cleaned_text", "") or block.get("original_text", "")
        if not text or not text.strip():
            return []

        page_number = block.get("page_number", 1)
        source_filename = block.get("source_filename", "")
        section_number = block.get("section_number")
        section_title = block.get("section_title")
        subsection = block.get("subsection")
        content_type = block.get("content_type", "page_section")
        category = block.get("category", "")
        document_title = block.get("document_title", "")
        document_code = block.get("document_code", "")
        effective_date = block.get("effective_date", "")
        quality_flags = block.get("quality_flags", [])
        square_rupee_flags = block.get("square_rupee_flags", 0)

        # Split text into chunks
        raw_chunks = split_text_with_financial_awareness(
            text,
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
        )

        chunks = []
        for idx, chunk_text in enumerate(raw_chunks):
            chunk_id = compute_chunk_id(
                source_filename, page_number, section_number, idx, chunk_text
            )

            char_count = len(chunk_text)
            word_count = len(chunk_text.split())

            # Track oversized chunks
            is_oversized = char_count > self.chunk_size * 1.5

            chunk_record = {
                "chunk_id": chunk_id,
                "parent_block_id": block.get("block_id", ""),
                "source_filename": source_filename,
                "document_title": document_title,
                "document_code": document_code,
                "category": category,
                "effective_date": effective_date,
                "page_number": page_number,
                "page_start": page_number,
                "page_end": page_number,
                "source_pages": [page_number],
                "section_number": section_number,
                "section_title": section_title,
                "subsection": subsection,
                "content_type": content_type,
                "chunk_index": idx,
                "text": chunk_text,
                "character_count": char_count,
                "word_count": word_count,
                "quality_flags": quality_flags,
                "square_rupee_flags": square_rupee_flags,
                "table_id": None,
                "chunking_strategy": "section_aware_recursive",
                "chunk_size_config": self.chunk_size,
                "chunk_overlap_config": self.chunk_overlap,
                "is_oversized": is_oversized,
            }

            chunks.append(chunk_record)

            if is_oversized:
                self.oversized_chunks.append(chunk_record)

        return chunks

    def chunk_table(
        self,
        table_record: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Chunk a validated table record into independently understandable
        table chunks.

        Each row or logical row group becomes a chunk that preserves
        column headers, row labels, cell values, units, and conditions.

        Args:
            table_record: A table record from tables.jsonl.

        Returns:
            List of table chunk dicts.
        """
        table_data = table_record.get("table_data", [])
        headers = table_record.get("headers", [])
        table_id = table_record.get("table_id", "")
        source_filename = table_record.get("source_filename", "")
        page_number = table_record.get("page_number", 1)
        category = table_record.get("category", "")
        document_title = table_record.get("document_title", "")
        document_code = table_record.get("document_code", "")
        effective_date = table_record.get("effective_date", "")
        table_identifier = table_record.get("table_identifier", "")

        if not table_data:
            return []

        chunks = []

        # Create a header reference chunk (first chunk includes headers)
        header_text = " | ".join(headers)
        header_chunk_text = f"Table: {table_identifier}\nHeaders: {header_text}\n"

        # Process each data row as a separate chunk
        for row_idx, row in enumerate(table_data[1:], start=1):  # Skip header row
            # Build row text with header context
            row_parts = []
            for col_idx, cell in enumerate(row):
                if col_idx < len(headers):
                    row_parts.append(f"{headers[col_idx]}: {cell}")
                else:
                    row_parts.append(f"Column {col_idx + 1}: {cell}")

            row_text = "; ".join(row_parts)

            # Combine header context with row data
            chunk_text = header_chunk_text + f"Row {row_idx}: {row_text}"

            chunk_id = compute_chunk_id(
                source_filename, page_number, f"Table{table_record.get('table_index', 1)}", row_idx, chunk_text
            )

            char_count = len(chunk_text)
            word_count = len(chunk_text.split())
            is_oversized = char_count > self.chunk_size * 1.5

            chunk_record = {
                "chunk_id": chunk_id,
                "parent_block_id": table_id,
                "source_filename": source_filename,
                "document_title": document_title,
                "document_code": document_code,
                "category": category,
                "effective_date": effective_date,
                "page_number": page_number,
                "page_start": page_number,
                "page_end": page_number,
                "source_pages": [page_number],
                "section_number": f"Table{table_record.get('table_index', 1)}",
                "section_title": table_identifier,
                "subsection": None,
                "content_type": "table",
                "chunk_index": row_idx - 1,
                "text": chunk_text,
                "character_count": char_count,
                "word_count": word_count,
                "quality_flags": [],
                "square_rupee_flags": 0,
                "table_id": table_id,
                "chunking_strategy": "table_aware_row",
                "chunk_size_config": self.chunk_size,
                "chunk_overlap_config": self.chunk_overlap,
                "is_oversized": is_oversized,
            }

            chunks.append(chunk_record)

            if is_oversized:
                self.oversized_chunks.append(chunk_record)

        return chunks

    def chunk_faq_pairs(
        self,
        text: str,
        block_metadata: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Chunk FAQ question-answer pairs, preserving question with answer.

        For long FAQ answers, splits at meaningful boundaries while
        retaining the question with each segment.

        Args:
            text: The text containing FAQ pairs.
            block_metadata: Metadata from the parent block.

        Returns:
            List of FAQ chunk dicts.
        """
        # Detect FAQ patterns: Q\d+: ... answer ...
        faq_pattern = re.compile(r"(Q\d+[:\.\-]\s*[^?]*\?\s*)(.+?)(?=Q\d+[:\.\-]|$)", re.DOTALL)
        matches = list(faq_pattern.finditer(text))

        if not matches:
            return []

        chunks = []
        source_filename = block_metadata.get("source_filename", "")
        page_number = block_metadata.get("page_number", 1)
        category = block_metadata.get("category", "")
        document_title = block_metadata.get("document_title", "")
        document_code = block_metadata.get("document_code", "")
        effective_date = block_metadata.get("effective_date", "")
        section_number = block_metadata.get("section_number")
        section_title = block_metadata.get("section_title")
        quality_flags = block_metadata.get("quality_flags", [])
        square_rupee_flags = block_metadata.get("square_rupee_flags", 0)

        for match_idx, match in enumerate(matches):
            question = match.group(1).strip()
            answer = match.group(2).strip()

            # If answer is short enough, keep as one chunk
            combined = question + " " + answer
            if len(combined) <= self.chunk_size:
                chunk_text = combined
                chunk_id = compute_chunk_id(
                    source_filename, page_number, section_number, match_idx, chunk_text
                )

                chunk_record = {
                    "chunk_id": chunk_id,
                    "parent_block_id": block_metadata.get("block_id", ""),
                    "source_filename": source_filename,
                    "document_title": document_title,
                    "document_code": document_code,
                    "category": category,
                    "effective_date": effective_date,
                    "page_number": page_number,
                    "page_start": page_number,
                    "page_end": page_number,
                    "source_pages": [page_number],
                    "section_number": section_number,
                    "section_title": section_title,
                    "subsection": None,
                    "content_type": "faq",
                    "chunk_index": match_idx,
                    "text": chunk_text,
                    "character_count": len(chunk_text),
                    "word_count": len(chunk_text.split()),
                    "quality_flags": quality_flags,
                    "square_rupee_flags": square_rupee_flags,
                    "table_id": None,
                    "chunking_strategy": "faq_aware",
                    "chunk_size_config": self.chunk_size,
                    "chunk_overlap_config": self.chunk_overlap,
                    "is_oversized": len(chunk_text) > self.chunk_size * 1.5,
                }
                chunks.append(chunk_record)
            else:
                # Split long answer but keep question with each segment
                answer_chunks = split_text_with_financial_awareness(
                    answer,
                    chunk_size=self.chunk_size - len(question) - 1,
                    chunk_overlap=self.chunk_overlap,
                )
                for seg_idx, answer_seg in enumerate(answer_chunks):
                    chunk_text = question + " " + answer_seg
                    chunk_id = compute_chunk_id(
                        source_filename, page_number, section_number,
                        match_idx * 100 + seg_idx, chunk_text
                    )

                    chunk_record = {
                        "chunk_id": chunk_id,
                        "parent_block_id": block_metadata.get("block_id", ""),
                        "source_filename": source_filename,
                        "document_title": document_title,
                        "document_code": document_code,
                        "category": category,
                        "effective_date": effective_date,
                        "page_number": page_number,
                        "page_start": page_number,
                        "page_end": page_number,
                        "source_pages": [page_number],
                        "section_number": section_number,
                        "section_title": section_title,
                        "subsection": None,
                        "content_type": "faq",
                        "chunk_index": match_idx,
                        "text": chunk_text,
                        "character_count": len(chunk_text),
                        "word_count": len(chunk_text.split()),
                        "quality_flags": quality_flags,
                        "square_rupee_flags": square_rupee_flags,
                        "table_id": None,
                        "chunking_strategy": "faq_aware_split",
                        "chunk_size_config": self.chunk_size,
                        "chunk_overlap_config": self.chunk_overlap,
                        "is_oversized": len(chunk_text) > self.chunk_size * 1.5,
                    }
                    chunks.append(chunk_record)

        return chunks


def test_chunker():
    """Quick chunking test using synthetic table-like text only."""
    sample_text = (
        "Section Example: Demo Product Terms\n"
        "This synthetic sample describes an example product and a fee table.\n"
        "Term Bucket | Standard Example Rate | Alternate Example Rate | Calculation\n"
        "Short term | Rate A | Rate B | At completion\n"
        "Medium term | Rate C | Rate D | Periodic calculation\n"
        "Long term | Rate E | Rate F | Periodic calculation\n"
        "Section Example 2: Early Closure Conditions\n"
        "The synthetic example contains a condition that changes the applicable terms.\n"
    )

    chunker = DocumentChunker(chunk_size=700, chunk_overlap=100)
    chunks = split_text_with_financial_awareness(sample_text, 700, 100)

    print(f"Total chunks: {len(chunks)}")
    for i, c in enumerate(chunks):
        print(f"\nChunk {i+1} ({len(c)} chars):")
        print(c[:200] + "..." if len(c) > 200 else c)


if __name__ == "__main__":
    test_chunker()
