"""
Semantic Retrieval Service for FinBase Financial RAG System

Provides a modular retrieval service that uses ChromaDB vector store and
SentenceTransformer embeddings to perform semantic search over financial
knowledge base documents.

Designed for Python 3.11 with chromadb 1.5.9 and sentence-transformers 6.3.0.
"""

import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStoreService


logger = logging.getLogger(__name__)


class RetrievalResult:
    """Represents a single retrieval result."""

    def __init__(
        self,
        rank: int,
        chunk_id: str,
        parent_chunk_id: Optional[str],
        text: str,
        similarity_score: float,
        distance: float,
        source_filename: str,
        document_title: str,
        document_code: str,
        category: str,
        effective_date: str,
        page_start: Optional[int],
        page_end: Optional[int],
        source_pages: List[int],
        section_number: Optional[str],
        section_title: Optional[str],
        content_type: str,
        quality_flags: List[Dict[str, Any]],
    ):
        self.rank = rank
        self.chunk_id = chunk_id
        self.parent_chunk_id = parent_chunk_id
        self.text = text
        self.similarity_score = similarity_score
        self.distance = distance
        self.source_filename = source_filename
        self.document_title = document_title
        self.document_code = document_code
        self.category = category
        self.effective_date = effective_date
        self.page_start = page_start
        self.page_end = page_end
        self.source_pages = source_pages
        self.section_number = section_number
        self.section_title = section_title
        self.content_type = content_type
        self.quality_flags = quality_flags

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return {
            "rank": self.rank,
            "chunk_id": self.chunk_id,
            "parent_chunk_id": self.parent_chunk_id,
            "text": self.text,
            "similarity_score": self.similarity_score,
            "distance": self.distance,
            "source_filename": self.source_filename,
            "document_title": self.document_title,
            "document_code": self.document_code,
            "category": self.category,
            "effective_date": self.effective_date,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "source_pages": self.source_pages,
            "section_number": self.section_number,
            "section_title": self.section_title,
            "content_type": self.content_type,
            "quality_flags": self.quality_flags,
        }


class RetrievalResponse:
    """Represents a complete retrieval response."""

    def __init__(
        self,
        original_query: str,
        normalized_query: str,
        requested_top_k: int,
        applied_filters: Dict[str, Any],
        applied_threshold: Optional[float],
        num_retrieved: int,
        query_embedding_latency: float,
        vector_search_latency: float,
        total_latency: float,
        results: List[RetrievalResult],
    ):
        self.original_query = original_query
        self.normalized_query = normalized_query
        self.requested_top_k = requested_top_k
        self.applied_filters = applied_filters
        self.applied_threshold = applied_threshold
        self.num_retrieved = num_retrieved
        self.query_embedding_latency = query_embedding_latency
        self.vector_search_latency = vector_search_latency
        self.total_latency = total_latency
        self.results = results

    def to_dict(self) -> Dict[str, Any]:
        """Convert response to dictionary."""
        return {
            "original_query": self.original_query,
            "normalized_query": self.normalized_query,
            "requested_top_k": self.requested_top_k,
            "applied_filters": self.applied_filters,
            "applied_threshold": self.applied_threshold,
            "num_retrieved": self.num_retrieved,
            "query_embedding_latency": self.query_embedding_latency,
            "vector_search_latency": self.vector_search_latency,
            "total_latency": self.total_latency,
            "results": [r.to_dict() for r in self.results],
        }


class RetrievalService:
    """
    Semantic retrieval service for FinBase financial knowledge base.

    Uses ChromaDB vector store with precomputed embeddings and
    sentence-transformers/all-MiniLM-L6-v2 for query embedding.

    ChromaDB cosine distance is converted to similarity as:
        similarity = 1 - distance
    """

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStoreService,
        default_top_k: int = 4,
        default_threshold: Optional[float] = None,
        enable_threshold: bool = True,
    ):
        """
        Initialize the retrieval service.

        Args:
            embedding_service: EmbeddingService instance for query embedding.
            vector_store: VectorStoreService instance for vector search.
            default_top_k: Default number of results to return.
            default_threshold: Default minimum similarity threshold (None = no threshold).
            enable_threshold: Whether threshold filtering is enabled.
        """
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.default_top_k = default_top_k
        self.default_threshold = default_threshold
        self.enable_threshold = enable_threshold

    def normalize_query(self, query: str) -> str:
        """
        Safely normalize query whitespace without altering content.

        Collapses multiple whitespace characters into single spaces,
        strips leading/trailing whitespace. Does not modify case or
        remove any characters.

        Args:
            query: Raw user query string.

        Returns:
            Normalized query string.
        """
        if not query:
            return ""
        return re.sub(r"\s+", " ", query.strip())

    def validate_query(self, query: str) -> bool:
        """
        Validate that a query is non-empty after normalization.

        Args:
            query: Query string to validate.

        Returns:
            True if the query is valid (non-empty after normalization).
        """
        return bool(self.normalize_query(query))

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        category_filter: Optional[str] = None,
        source_filename_filter: Optional[str] = None,
        content_type_filter: Optional[str] = None,
        similarity_threshold: Optional[float] = None,
        enable_threshold_filter: Optional[bool] = None,
    ) -> RetrievalResponse:
        """
        Perform semantic retrieval for a user query.

        Args:
            query: User query string.
            top_k: Number of results to return (uses default if None).
            category_filter: Optional category filter.
            source_filename_filter: Optional source filename filter.
            content_type_filter: Optional content type filter.
            similarity_threshold: Minimum similarity threshold.
            enable_threshold_filter: Whether to apply threshold filtering.

        Returns:
            RetrievalResponse with ranked results and timing information.
        """
        total_start = time.time()

        # Normalize query
        normalized_query = self.normalize_query(query)

        # Validate query
        if not normalized_query:
            return RetrievalResponse(
                original_query=query,
                normalized_query=normalized_query,
                requested_top_k=top_k or self.default_top_k,
                applied_filters={},
                applied_threshold=None,
                num_retrieved=0,
                query_embedding_latency=0.0,
                vector_search_latency=0.0,
                total_latency=time.time() - total_start,
                results=[],
            )

        # Determine parameters
        k = top_k if top_k is not None else self.default_top_k
        threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else self.default_threshold
        )
        apply_threshold = (
            enable_threshold_filter
            if enable_threshold_filter is not None
            else self.enable_threshold
        )

        # Build ChromaDB where filter
        where_filter: Dict[str, Any] = {}
        if category_filter:
            where_filter["category"] = category_filter
        if source_filename_filter:
            where_filter["source_filename"] = source_filename_filter
        if content_type_filter:
            where_filter["content_type"] = content_type_filter

        applied_filters = {
            "category": category_filter,
            "source_filename": source_filename_filter,
            "content_type": content_type_filter,
        }
        # Remove None values
        applied_filters = {k: v for k, v in applied_filters.items() if v is not None}

        # Step 1: Generate query embedding
        query_start = time.time()
        query_embedding = self.embedding_service.encode_single(normalized_query)
        query_embedding_latency = time.time() - query_start

        # Step 2: Vector search
        search_start = time.time()
        raw_results = self.vector_store.query(
            query_embedding=query_embedding.tolist(),
            n_results=k,
            where=where_filter if where_filter else None,
        )
        vector_search_latency = time.time() - search_start

        # Step 3: Process results
        results = []
        ids = raw_results.get("ids", [[]])[0] if raw_results.get("ids") else []
        distances = raw_results.get("distances", [[]])[0] if raw_results.get("distances") else []
        documents = raw_results.get("documents", [[]])[0] if raw_results.get("documents") else []
        metadatas = raw_results.get("metadatas", [[]])[0] if raw_results.get("metadatas") else []

        for i in range(len(ids)):
            rank = i + 1
            chunk_id = ids[i]
            distance = distances[i] if i < len(distances) else float("inf")
            # ChromaDB cosine distance: similarity = 1 - distance
            similarity = 1.0 - distance

            # Apply threshold filter
            if apply_threshold and threshold is not None:
                if similarity < threshold:
                    continue

            metadata = metadatas[i] if i < len(metadatas) else {}
            document = documents[i] if i < len(documents) else ""

            # Parse source_pages from JSON string
            source_pages = []
            sp = metadata.get("source_pages", "[]")
            if isinstance(sp, str):
                try:
                    import json as _json
                    source_pages = _json.loads(sp)
                except Exception:
                    source_pages = []
            elif isinstance(sp, list):
                source_pages = sp

            # Parse quality_flags from JSON string
            quality_flags = []
            qf = metadata.get("quality_flags", "[]")
            if isinstance(qf, str):
                try:
                    import json as _json
                    quality_flags = _json.loads(qf)
                except Exception:
                    quality_flags = []
            elif isinstance(qf, list):
                quality_flags = qf

            result = RetrievalResult(
                rank=rank,
                chunk_id=chunk_id,
                parent_chunk_id=metadata.get("parent_chunk_id"),
                text=document,
                similarity_score=similarity,
                distance=distance,
                source_filename=metadata.get("source_filename", ""),
                document_title=metadata.get("document_title", ""),
                document_code=metadata.get("document_code", ""),
                category=metadata.get("category", ""),
                effective_date=metadata.get("effective_date", ""),
                page_start=metadata.get("page_start"),
                page_end=metadata.get("page_end"),
                source_pages=source_pages,
                section_number=metadata.get("section_number"),
                section_title=metadata.get("section_title"),
                content_type=metadata.get("content_type", ""),
                quality_flags=quality_flags,
            )
            results.append(result)

        total_latency = time.time() - total_start

        return RetrievalResponse(
            original_query=query,
            normalized_query=normalized_query,
            requested_top_k=k,
            applied_filters=applied_filters,
            applied_threshold=threshold if apply_threshold else None,
            num_retrieved=len(results),
            query_embedding_latency=query_embedding_latency,
            vector_search_latency=vector_search_latency,
            total_latency=total_latency,
            results=results,
        )

    def retrieve_batch(
        self,
        queries: List[str],
        top_k: Optional[int] = None,
        **kwargs,
    ) -> List[RetrievalResponse]:
        """
        Retrieve results for multiple queries.

        Args:
            queries: List of query strings.
            top_k: Number of results per query.
            **kwargs: Additional arguments passed to retrieve().

        Returns:
            List of RetrievalResponse objects.
        """
        return [self.retrieve(q, top_k=top_k, **kwargs) for q in queries]


if __name__ == "__main__":
    # Quick test
    from app.services.embedding_service import EmbeddingService
    from app.services.vector_store import VectorStoreService

    embedding_service = EmbeddingService()
    embedding_service.load_model()

    vector_store = VectorStoreService()
    vector_store.initialize()

    service = RetrievalService(embedding_service, vector_store)

    response = service.retrieve("What is the personal loan foreclosure charge?", top_k=3)
    print(f"Query: {response.original_query}")
    print(f"Normalized: {response.normalized_query}")
    print(f"Results: {response.num_retrieved}")
    print(f"Total latency: {response.total_latency:.3f}s")
    for r in response.results:
        print(f"  Rank {r.rank}: {r.similarity_score:.4f} | {r.source_filename} | {r.text[:80]}...")
