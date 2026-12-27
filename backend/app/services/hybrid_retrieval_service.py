"""
Hybrid Retrieval Service for FinBase Financial RAG System

Combines semantic retrieval (ChromaDB + SentenceTransformer) with BM25 keyword
retrieval using Reciprocal Rank Fusion (RRF).

RRF formula: score = sum(1 / (k + rank_i)) for each retrieval method r
where the document appears, where k is the RRF constant (default 60).

Designed for Python 3.11 with chromadb 1.5.9 and rank-bm25 0.2.2.
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add project root to path for imports
import sys

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from app.services.embedding_service import EmbeddingService
from app.services.bm25_service import BM25Service
from app.services.vector_store import VectorStoreService


logger = logging.getLogger(__name__)


class HybridRetrievalResult:
    """Represents a single hybrid retrieval result."""

    def __init__(
        self,
        rank: int,
        chunk_id: str,
        parent_chunk_id: Optional[str],
        text: str,
        rrf_score: float,
        semantic_score: Optional[float],
        semantic_distance: Optional[float],
        bm25_score: Optional[float],
        semantic_rank: Optional[int],
        bm25_rank: Optional[int],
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
        retrieval_methods: List[str],
    ):
        self.rank = rank
        self.chunk_id = chunk_id
        self.parent_chunk_id = parent_chunk_id
        self.text = text
        self.rrf_score = rrf_score
        self.semantic_score = semantic_score
        self.semantic_distance = semantic_distance
        self.bm25_score = bm25_score
        self.semantic_rank = semantic_rank
        self.bm25_rank = bm25_rank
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
        self.retrieval_methods = retrieval_methods

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return {
            "rank": self.rank,
            "chunk_id": self.chunk_id,
            "parent_chunk_id": self.parent_chunk_id,
            "text": self.text,
            "rrf_score": self.rrf_score,
            "semantic_score": self.semantic_score,
            "semantic_distance": self.semantic_distance,
            "bm25_score": self.bm25_score,
            "semantic_rank": self.semantic_rank,
            "bm25_rank": self.bm25_rank,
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
            "retrieval_methods": self.retrieval_methods,
        }


class HybridRetrievalResponse:
    """Represents a complete hybrid retrieval response."""

    def __init__(
        self,
        original_query: str,
        normalized_query: str,
        requested_top_k: int,
        applied_filters: Dict[str, Any],
        applied_threshold: Optional[float],
        num_retrieved: int,
        query_embedding_latency: float,
        bm25_latency: float,
        rrf_fusion_latency: float,
        total_latency: float,
        results: List[HybridRetrievalResult],
        semantic_candidate_count: int,
        bm25_candidate_count: int,
    ):
        self.original_query = original_query
        self.normalized_query = normalized_query
        self.requested_top_k = requested_top_k
        self.applied_filters = applied_filters
        self.applied_threshold = applied_threshold
        self.num_retrieved = num_retrieved
        self.query_embedding_latency = query_embedding_latency
        self.bm25_latency = bm25_latency
        self.rrf_fusion_latency = rrf_fusion_latency
        self.total_latency = total_latency
        self.results = results
        self.semantic_candidate_count = semantic_candidate_count
        self.bm25_candidate_count = bm25_candidate_count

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
            "bm25_latency": self.bm25_latency,
            "rrf_fusion_latency": self.rrf_fusion_latency,
            "total_latency": self.total_latency,
            "semantic_candidate_count": self.semantic_candidate_count,
            "bm25_candidate_count": self.bm25_candidate_count,
            "results": [r.to_dict() for r in self.results],
        }


class HybridRetrievalService:
    """
    Hybrid retrieval service combining semantic (vector) and keyword (BM25)
    retrieval using Reciprocal Rank Fusion (RRF).

    RRF formula: score = sum(1 / (k + rank_i)) for each retrieval method r
    where the document appears, where k is the RRF constant (default 60).
    """

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStoreService,
        bm25_service: BM25Service,
        default_top_k: int = 4,
        default_threshold: Optional[float] = None,
        enable_threshold: bool = True,
        semantic_candidate_count: int = 20,
        bm25_candidate_count: int = 20,
        rrf_constant: int = 60,
        semantic_weight: float = 1.0,
        keyword_weight: float = 1.0,
    ):
        """
        Initialize the hybrid retrieval service.

        Args:
            embedding_service: EmbeddingService instance for query embedding.
            vector_store: VectorStoreService instance for semantic search.
            bm25_service: BM25Service instance for keyword search.
            default_top_k: Default number of results to return.
            default_threshold: Default minimum similarity threshold.
            enable_threshold: Whether threshold filtering is enabled.
            semantic_candidate_count: Number of candidates from semantic search.
            bm25_candidate_count: Number of candidates from BM25 search.
            rrf_constant: RRF constant k (default 60).
            semantic_weight: Weight for semantic scores (default 1.0).
            keyword_weight: Weight for keyword scores (default 1.0).
        """
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_service = bm25_service
        self.default_top_k = default_top_k
        self.default_threshold = default_threshold
        self.enable_threshold = enable_threshold
        self.semantic_candidate_count = semantic_candidate_count
        self.bm25_candidate_count = bm25_candidate_count
        self.rrf_constant = rrf_constant
        self.semantic_weight = semantic_weight
        self.keyword_weight = keyword_weight

    @staticmethod
    def _parse_source_pages(value: Any) -> List[int]:
        """Normalize source_pages metadata stored as string, list, or None."""
        if value is None or value == "":
            return []
        if isinstance(value, list):
            pages = value
        elif isinstance(value, str):
            try:
                parsed = json.loads(value)
                pages = parsed if isinstance(parsed, list) else [parsed]
            except (ValueError, TypeError):
                pages = re.findall(r"\d+", value)
        else:
            pages = [value]
        result = []
        for p in pages:
            try:
                result.append(int(p))
            except (ValueError, TypeError):
                continue
        return result

    def normalize_query(self, query: str) -> str:
        """Normalize query whitespace."""
        if not query:
            return ""
        import re

        return re.sub(r"\s+", " ", query.strip())

    def validate_query(self, query: str) -> bool:
        """Validate that a query is non-empty after normalization."""
        return bool(self.normalize_query(query))

    def _rrf_score(
        self,
        semantic_rank: Optional[int],
        bm25_rank: Optional[int],
        k: int = 60,
    ) -> float:
        """
        Compute Reciprocal Rank Fusion score.

        score = sum(1 / (k + rank_i)) for each method where the doc appears.

        Args:
            semantic_rank: Rank in semantic results (1-based), or None.
            bm25_rank: Rank in BM25 results (1-based), or None.
            k: RRF constant (default 60).

        Returns:
            RRF score.
        """
        score = 0.0
        if semantic_rank is not None:
            score += self.semantic_weight * (1.0 / (k + semantic_rank))
        if bm25_rank is not None:
            score += self.keyword_weight * (1.0 / (k + bm25_rank))
        return score

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        category_filter: Optional[str] = None,
        source_filename_filter: Optional[str] = None,
        content_type_filter: Optional[str] = None,
        similarity_threshold: Optional[float] = None,
        enable_threshold_filter: Optional[bool] = None,
        semantic_candidate_count: Optional[int] = None,
        bm25_candidate_count: Optional[int] = None,
        rrf_constant: Optional[int] = None,
    ) -> HybridRetrievalResponse:
        """
        Perform hybrid retrieval for a user query.

        Args:
            query: User query string.
            top_k: Number of results to return.
            category_filter: Optional category filter.
            source_filename_filter: Optional source filename filter.
            content_type_filter: Optional content type filter.
            similarity_threshold: Minimum similarity threshold.
            enable_threshold_filter: Whether to apply threshold filtering.
            semantic_candidate_count: Number of semantic candidates.
            bm25_candidate_count: Number of BM25 candidates.
            rrf_constant: RRF constant k.

        Returns:
            HybridRetrievalResponse with ranked results and timing info.
        """
        total_start = time.time()

        # Normalize query
        normalized_query = self.normalize_query(query)

        # Validate query
        if not normalized_query:
            return HybridRetrievalResponse(
                original_query=query,
                normalized_query=normalized_query,
                requested_top_k=top_k or self.default_top_k,
                applied_filters={},
                applied_threshold=None,
                num_retrieved=0,
                query_embedding_latency=0.0,
                bm25_latency=0.0,
                rrf_fusion_latency=0.0,
                total_latency=time.time() - total_start,
                results=[],
                semantic_candidate_count=0,
                bm25_candidate_count=0,
            )

        # Determine parameters
        k = top_k if top_k is not None else self.default_top_k
        semantic_k = (
            semantic_candidate_count
            if semantic_candidate_count is not None
            else self.semantic_candidate_count
        )
        bm25_k = (
            bm25_candidate_count
            if bm25_candidate_count is not None
            else self.bm25_candidate_count
        )
        rrf_k = rrf_constant if rrf_constant is not None else self.rrf_constant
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

        # Build metadata filter for both retrieval methods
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
        applied_filters = {k: v for k, v in applied_filters.items() if v is not None}

        # Step 1: Generate query embedding (for semantic search)
        query_start = time.time()
        query_embedding = self.embedding_service.encode_single(normalized_query)
        query_embedding_latency = time.time() - query_start

        # Step 2: Semantic retrieval via ChromaDB
        semantic_start = time.time()
        semantic_raw = self.vector_store.query(
            query_embedding=query_embedding.tolist(),
            n_results=semantic_k,
            where=where_filter if where_filter else None,
        )
        semantic_latency = time.time() - semantic_start

        # Step 3: BM25 retrieval
        bm25_start = time.time()
        bm25_raw = self.bm25_service.retrieve(
            normalized_query,
            top_k=bm25_k,
            where=where_filter if where_filter else None,
        )
        bm25_latency = time.time() - bm25_start

        # Step 4: Build result maps from semantic results
        semantic_ids = (
            semantic_raw.get("ids", [[]])[0] if semantic_raw.get("ids") else []
        )
        semantic_distances = (
            semantic_raw.get("distances", [[]])[0]
            if semantic_raw.get("distances")
            else []
        )
        semantic_documents = (
            semantic_raw.get("documents", [[]])[0]
            if semantic_raw.get("documents")
            else []
        )
        semantic_metadatas = (
            semantic_raw.get("metadatas", [[]])[0]
            if semantic_raw.get("metadatas")
            else []
        )

        semantic_rank_map: Dict[str, int] = {}
        semantic_score_map: Dict[str, float] = {}
        semantic_distance_map: Dict[str, float] = {}
        semantic_doc_map: Dict[str, str] = {}
        semantic_meta_map: Dict[str, Dict[str, Any]] = {}

        for i in range(len(semantic_ids)):
            rank = i + 1
            cid = semantic_ids[i]
            distance = (
                semantic_distances[i] if i < len(semantic_distances) else float("inf")
            )
            similarity = 1.0 - distance
            semantic_rank_map[cid] = rank
            semantic_score_map[cid] = similarity
            semantic_distance_map[cid] = distance
            semantic_doc_map[cid] = (
                semantic_documents[i] if i < len(semantic_documents) else ""
            )
            semantic_meta_map[cid] = (
                semantic_metadatas[i] if i < len(semantic_metadatas) else {}
            )

        # Step 5: Build result maps from BM25 results
        bm25_ids = (
            bm25_raw.get("ids", [[]])[0] if bm25_raw.get("ids") else []
        )
        bm25_scores = (
            bm25_raw.get("scores", [[]])[0] if bm25_raw.get("scores") else []
        )
        bm25_documents = (
            bm25_raw.get("documents", [[]])[0]
            if bm25_raw.get("documents")
            else []
        )
        bm25_metadatas = (
            bm25_raw.get("metadatas", [[]])[0]
            if bm25_raw.get("metadatas")
            else []
        )

        bm25_rank_map: Dict[str, int] = {}
        bm25_score_map: Dict[str, float] = {}
        bm25_doc_map: Dict[str, str] = {}
        bm25_meta_map: Dict[str, Dict[str, Any]] = {}

        for i in range(len(bm25_ids)):
            rank = i + 1
            cid = bm25_ids[i]
            score = bm25_scores[i] if i < len(bm25_scores) else 0.0
            bm25_rank_map[cid] = rank
            bm25_score_map[cid] = score
            bm25_doc_map[cid] = (
                bm25_documents[i] if i < len(bm25_documents) else ""
            )
            bm25_meta_map[cid] = (
                bm25_metadatas[i] if i < len(bm25_metadatas) else {}
            )

        # Step 6: Fuse results using RRF
        all_chunk_ids = set(semantic_rank_map.keys()) | set(bm25_rank_map.keys())

        fused_results: List[HybridRetrievalResult] = []

        for cid in all_chunk_ids:
            sem_rank = semantic_rank_map.get(cid)
            bm25_rank = bm25_rank_map.get(cid)

            rrf_score = self._rrf_score(sem_rank, bm25_rank, k=rrf_k)

            # Get document text and metadata (prefer semantic, fallback to BM25)
            doc_text = semantic_doc_map.get(
                cid, bm25_doc_map.get(cid, "")
            )
            metadata = semantic_meta_map.get(
                cid, bm25_meta_map.get(cid, {})
            )

            # Apply threshold filter if enabled
            sem_score = semantic_score_map.get(cid)
            if apply_threshold and threshold is not None:
                if sem_score is None or sem_score < threshold:
                    continue

            result = HybridRetrievalResult(
                rank=0,  # Will be set after sorting
                chunk_id=cid,
                parent_chunk_id=metadata.get("parent_chunk_id"),
                text=doc_text,
                rrf_score=rrf_score,
                semantic_score=sem_score,
                semantic_distance=semantic_distance_map.get(cid),
                bm25_score=bm25_score_map.get(cid),
                semantic_rank=sem_rank,
                bm25_rank=bm25_rank,
                source_filename=metadata.get("source_filename", ""),
                document_title=metadata.get("document_title", ""),
                document_code=metadata.get("document_code", ""),
                category=metadata.get("category", ""),
                effective_date=metadata.get("effective_date", ""),
                page_start=metadata.get("page_start"),
                page_end=metadata.get("page_end"),
                source_pages=self._parse_source_pages(metadata.get("source_pages", [])),
                section_number=metadata.get("section_number"),
                section_title=metadata.get("section_title"),
                content_type=metadata.get("content_type", ""),
                quality_flags=metadata.get("quality_flags", []),
                retrieval_methods=[],
            )

            # Build retrieval methods list
            methods = []
            if sem_rank is not None:
                methods.append("semantic")
            if bm25_rank is not None:
                methods.append("bm25")
            result.retrieval_methods = methods

            fused_results.append(result)

        # Sort by RRF score descending
        fused_results.sort(key=lambda r: r.rrf_score, reverse=True)

        # Assign final ranks
        for i, result in enumerate(fused_results):
            result.rank = i + 1

        # Trim to top_k
        fused_results = fused_results[:k]

        rrf_latency = time.time() - bm25_start
        total_latency = time.time() - total_start

        return HybridRetrievalResponse(
            original_query=query,
            normalized_query=normalized_query,
            requested_top_k=k,
            applied_filters=applied_filters,
            applied_threshold=threshold if apply_threshold else None,
            num_retrieved=len(fused_results),
            query_embedding_latency=query_embedding_latency,
            bm25_latency=bm25_latency,
            rrf_fusion_latency=rrf_latency,
            total_latency=total_latency,
            results=fused_results,
            semantic_candidate_count=len(semantic_ids),
            bm25_candidate_count=len(bm25_ids),
        )


if __name__ == "__main__":
    # Quick test
    from app.services.embedding_service import EmbeddingService
    from app.services.vector_store import VectorStoreService

    emb_svc = EmbeddingService()
    emb_svc.load_model()

    vs = VectorStoreService()
    vs.initialize()

    bm25 = BM25Service()
    # Need to index BM25 with the same documents as ChromaDB
    # For now, just show the service can be created
    hs = HybridRetrievalService(emb_svc, vs, bm25)
    print("HybridRetrievalService created successfully")