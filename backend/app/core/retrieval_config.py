"""
Retrieval Configuration for FinBase Financial RAG System

Supports multiple retrieval modes:
- semantic: Vector search only
- bm25: Keyword search only
- hybrid: Vector + BM25 with RRF
- hybrid_reranked: Hybrid + cross-encoder reranking
- hybrid_reranked_expanded: Hybrid + reranking + duplicate suppression + context expansion
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass
class RetrievalConfig:
    """
    Configuration for retrieval modes and parameters.

    Do not force a universal similarity threshold - Phase 5 results show
    that answerable and unanswerable similarity distributions overlap
    significantly (0.61 max similarity for unanswerable questions).
    """

    # Core retrieval mode
    mode: str = "hybrid"  # semantic, bm25, hybrid, hybrid_reranked, hybrid_reranked_expanded

    # Candidate counts
    semantic_candidate_count: int = 20
    bm25_candidate_count: int = 20
    rerank_candidate_count: int = 20

    # Final top-K
    top_k: int = 4

    # RRF configuration
    rrf_constant: int = 60
    semantic_weight: float = 1.0
    keyword_weight: float = 1.0

    # Reranking
    enable_reranking: bool = False
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"
    rerank_device: str = "cpu"
    rerank_max_length: int = 256

    # Duplicate suppression
    enable_dedup: bool = False
    dedup_exact_threshold: float = 1.0
    dedup_near_threshold: float = 0.85
    dedup_preserve_conditions: bool = True

    # Context expansion
    enable_context_expansion: bool = False
    max_context_chunks: int = 5
    max_context_tokens: int = 1500
    expand_same_section: bool = True
    expand_adjacent_pages: bool = True
    expand_related_sections: bool = True

    # Similarity threshold
    similarity_threshold: Optional[float] = None
    enable_threshold_filter: bool = False

    # Metadata filters
    category_filter: Optional[str] = None
    source_filename_filter: Optional[str] = None
    content_type_filter: Optional[str] = None

    # Quality handling
    min_reliability_score: float = 0.0
    filter_unreliable_financial: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RetrievalConfig":
        """Create config from dictionary."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


# Predefined configuration presets
RETRIEVAL_PRESETS: Dict[str, RetrievalConfig] = {
    "semantic": RetrievalConfig(
        mode="semantic",
        semantic_candidate_count=20,
        top_k=4,
    ),
    "bm25": RetrievalConfig(
        mode="bm25",
        bm25_candidate_count=20,
        top_k=4,
    ),
    "hybrid": RetrievalConfig(
        mode="hybrid",
        semantic_candidate_count=20,
        bm25_candidate_count=20,
        top_k=4,
        rrf_constant=60,
        semantic_weight=1.0,
        keyword_weight=1.0,
    ),
    "hybrid_reranked": RetrievalConfig(
        mode="hybrid_reranked",
        semantic_candidate_count=20,
        bm25_candidate_count=20,
        top_k=4,
        rrf_constant=60,
        semantic_weight=1.0,
        keyword_weight=1.0,
        enable_reranking=True,
        rerank_candidate_count=20,
    ),
    "hybrid_reranked_expanded": RetrievalConfig(
        mode="hybrid_reranked_expanded",
        semantic_candidate_count=20,
        bm25_candidate_count=20,
        top_k=4,
        rrf_constant=60,
        semantic_weight=1.0,
        keyword_weight=1.0,
        enable_reranking=True,
        rerank_candidate_count=20,
        enable_dedup=True,
        dedup_exact_threshold=1.0,
        dedup_near_threshold=0.85,
        dedup_preserve_conditions=True,
        enable_context_expansion=True,
        max_context_chunks=5,
        max_context_tokens=1500,
        expand_same_section=True,
        expand_adjacent_pages=True,
        expand_related_sections=True,
    ),
}


def get_config(mode: str) -> RetrievalConfig:
    """
    Get a predefined retrieval configuration by mode name.

    Args:
        mode: Configuration mode name.

    Returns:
        RetrievalConfig instance.

    Raises:
        ValueError: If mode is not recognized.
    """
    if mode not in RETRIEVAL_PRESETS:
        raise ValueError(
            f"Unknown retrieval mode: {mode}. "
            f"Available modes: {list(RETRIEVAL_PRESETS.keys())}"
        )
    return RETRIEVAL_PRESETS[mode]


if __name__ == "__main__":
    # Quick test
    config = get_config("hybrid_reranked_expanded")
    print(f"Config: {config.mode}")
    print(f"  top_k: {config.top_k}")
    print(f"  rrf_constant: {config.rrf_constant}")
    print(f"  enable_reranking: {config.enable_reranking}")
    print(f"  enable_dedup: {config.enable_dedup}")
    print(f"  enable_context_expansion: {config.enable_context_expansion}")