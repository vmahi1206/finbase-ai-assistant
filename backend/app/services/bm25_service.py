"""
BM25 Keyword Retrieval Service for FinBase Financial RAG System

Uses rank_bm25 BM25Okapi for keyword-based retrieval over document chunks.
Provides a financial-domain tokenizer that preserves financial terms, numbers,
percentages, currency amounts, product names, policy codes, and abbreviations.

Designed for Python 3.11 with rank-bm25 0.2.2.
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rank_bm25 import BM25Okapi


logger = logging.getLogger(__name__)


class BM25Service:
    """
    BM25 keyword retrieval service for FinBase financial knowledge base.

    Uses BM25Okapi from rank-bm25 for keyword-based retrieval over document
    chunks. Uses a financial-domain tokenizer that preserves financial terms,
    numbers, percentages, currency amounts, product names, policy codes, and
    abbreviations (FD, UPI, KYC, GST, APR).
    """

    def __init__(self):
        self.tokenized_corpus: List[List[str]] = []
        self.documents: List[str] = []
        self.metadatas: List[Dict[str, Any]] = []
        self.ids: List[str] = []
        self.bm25: Optional[BM25Okapi] = None
        self._initialized = False

    # ------------------------------------------------------------------
    # Tokenizer
    # ------------------------------------------------------------------
    @staticmethod
    def tokenize(text: str) -> List[str]:
        """
        Tokenize text for BM25 indexing/search.

        Financial-domain tokenizer that:
        - Normalizes case to lowercase
        - Preserves numbers, decimals, percentages
        - Preserves Indian-format numbers (1,00,000)
        - Preserves currency symbols (₹, $, €)
        - Preserves product names and policy codes (Neo, Luxe, Metal, PL-01, etc.)
        - Preserves abbreviations (FD, UPI, KYC, GST, APR, EMI)
        - Preserves condition words (before, after, first, within, minimum,
          maximum, not, except, plus, minus)
        - Splits on whitespace and punctuation but keeps financial patterns
          intact
        """
        if not text:
            return []

        text = text.lower()

        # Token pattern: preserve financial patterns and word characters
        # Matches:
        #   - Indian format numbers: 1,00,000
        #   - Regular numbers with decimals: 3.50, 7.50
        #   - Percentages: 3.50%, 18%
        #   - Currency amounts: ₹1,000, $5,000
        #   - Alphanumeric codes: PL-01, CC-SEC-401, FB-POL-FDW-2026-V3
        #   - Words: fixed, deposit, interest, etc.
        #   - Condition words: before, after, first, within, minimum, maximum,
        #     not, except, plus, minus
        pattern = re.compile(
            r"""(?x)
            (?:₹|\$|€|£)?            # optional currency symbol
            \d{1,3}(?:,\d{2,3})+(?:\.\d+)?  # Indian format: 1,00,000
            | \d+\.\d+%?             # decimal with optional percent: 3.50, 3.50%
            | \d+%                   # integer percent: 3%
            | \d+                    # plain integer
            | [a-zA-Z][a-zA-Z0-9\-]* # words and alphanumeric codes: Neo, PL-01, FD
        """
        )
        tokens = pattern.findall(text)
        return [t.lower() for t in tokens]

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------
    def index(
        self,
        ids: List[str],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ) -> None:
        """
        Index documents for BM25 retrieval.

        Args:
            ids: Unique chunk IDs for each record.
            documents: Original text content for each record.
            metadatas: Metadata dictionaries for each record.
        """
        self.ids = list(ids)
        self.documents = list(documents)
        self.metadatas = list(metadatas)

        # Tokenize all documents
        self.tokenized_corpus = [self.tokenize(doc) for doc in documents]

        # Build BM25 index
        self.bm25 = BM25Okapi(self.tokenized_corpus)
        self._initialized = True

        logger.info(
            "BM25 index built with %d documents", len(self.documents)
        )

    def is_initialized(self) -> bool:
        """Return whether the index has been built."""
        return self._initialized and self.bm25 is not None

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------
    def retrieve(
        self,
        query: str,
        top_k: int = 10,
        where: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Retrieve top-K documents using BM25 keyword search.

        Args:
            query: User query string.
            top_k: Number of results to return.
            where: Optional metadata filter dictionary with keys matching
                metadata field names. Only exact match filters are supported.

        Returns:
            Dictionary with query results including IDs, scores, documents,
            and metadatas. Only results with non-zero BM25 scores are
            returned (zero-score matches are not meaningful).
        """
        if not self._initialized or self.bm25 is None:
            raise RuntimeError("BM25 index not initialized. Call index() first.")

        start_time = time.time()

        # Tokenize query
        query_tokens = self.tokenize(query)

        if not query_tokens:
            return {
                "ids": [[]],
                "scores": [[]],
                "documents": [[]],
                "metadatas": [[]],
                "query_latency": 0.0,
                "query_tokens": [],
            }

        # Get BM25 scores for all documents
        scores = self.bm25.get_scores(query_tokens)

        # Create list of (index, score) pairs and sort by score descending
        scored_indices = [
            (i, score) for i, score in enumerate(scores) if score > 0
        ]
        scored_indices.sort(key=lambda x: x[1], reverse=True)

        # Apply metadata filter if specified
        filtered_results = []
        for idx, score in scored_indices:
            metadata = self.metadatas[idx]
            if where and not self._matches_filter(metadata, where):
                continue
            filtered_results.append((idx, score))

        # Take top-K
        top_results = filtered_results[:top_k]

        # Build result lists
        result_ids = []
        result_scores = []
        result_documents = []
        result_metadatas = []

        for idx, score in top_results:
            result_ids.append(self.ids[idx])
            result_scores.append(float(score))
            result_documents.append(self.documents[idx])
            result_metadatas.append(self.metadatas[idx])

        query_latency = time.time() - start_time

        return {
            "ids": [result_ids],
            "scores": [result_scores],
            "documents": [result_documents],
            "metadatas": [result_metadatas],
            "query_latency": query_latency,
            "query_tokens": query_tokens,
            "total_candidates": len(scored_indices),
            "filtered_candidates": len(filtered_results),
        }

    def _matches_filter(
        self, metadata: Dict[str, Any], where: Dict[str, Any]
    ) -> bool:
        """
        Check if metadata matches all filter criteria.

        Args:
            metadata: Document metadata dictionary.
            where: Filter dictionary with key-value pairs.

        Returns:
            True if metadata matches all filter criteria.
        """
        for key, value in where.items():
            if key not in metadata:
                return False
            if metadata[key] != value:
                return False
        return True

    def get_document_by_id(self, chunk_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a document by its chunk ID.

        Args:
            chunk_id: The chunk ID to look up.

        Returns:
            Dictionary with id, document, metadata, or None if not found.
        """
        if chunk_id not in self.ids:
            return None
        idx = self.ids.index(chunk_id)
        return {
            "id": self.ids[idx],
            "document": self.documents[idx],
            "metadata": self.metadatas[idx],
        }


if __name__ == "__main__":
    # Synthetic BM25 example only; no supplied policy text.
    docs = [
        "Synthetic plan alpha describes an example service charge and timing condition.",
        "Synthetic savings example describes a customer category and an interest term.",
        "Synthetic card example describes a general membership-fee category.",
        "Synthetic transfer example describes a verification window.",
    ]
    ids = ["doc_0", "doc_1", "doc_2", "doc_3"]
    metadatas = [
        {"category": "Example", "source_filename": "synthetic-example.txt"},
        {"category": "Example", "source_filename": "synthetic-example.txt"},
        {"category": "Example", "source_filename": "synthetic-example.txt"},
        {"category": "Example", "source_filename": "synthetic-example.txt"},
    ]

    service = BM25Service()
    service.index(ids, docs, metadatas)

    results = service.retrieve("synthetic example service charge", top_k=3)
    print("Query: synthetic example service charge")
    print(f"Candidates: {results['total_candidates']}, Filtered: {results['filtered_candidates']}")
    for i, (cid, score, doc) in enumerate(zip(
        results["ids"][0], results["scores"][0], results["documents"][0]
    )):
        print(f"  Rank {i+1}: score={score:.4f} | {cid} | {doc[:80]}...")
