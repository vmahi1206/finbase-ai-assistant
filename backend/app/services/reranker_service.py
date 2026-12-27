"""
Cross-Encoder Reranking Service for FinBase Financial RAG System

Uses sentence-transformers/cross-encoder/ms-marco-MiniLM-L6-v2 to rerank
retrieved chunks based on query-passage relevance.

Designed for Python 3.11 with sentence-transformers 6.3.0 on CPU.
"""

import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add project root to path for imports
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from sentence_transformers import CrossEncoder


logger = logging.getLogger(__name__)


class RerankerService:
    """
    Cross-Encoder reranking service for FinBase financial RAG system.

    Uses cross-encoder/ms-marco-MiniLM-L6-v2 to rerank retrieved chunks
    based on query-passage relevance. Loads the model once per instance.

    Cross-encoder scores are raw logits, not calibrated probabilities.
    Higher scores indicate higher relevance.
    """

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L6-v2",
        device: str = "cpu",
        max_length: int = 256,
    ):
        """
        Initialize the reranker service.

        Args:
            model_name: Cross-encoder model name.
            device: Device to run the model on ('cpu' or 'cuda').
            max_length: Maximum sequence length for tokenization.
        """
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self.model: Optional[CrossEncoder] = None
        self._model_loaded = False
        self._load_time: Optional[float] = None

    def load_model(self) -> None:
        """Load the CrossEncoder model. Loaded once per instance."""
        if self._model_loaded:
            logger.info("Model already loaded: %s", self.model_name)
            return

        start_time = time.time()
        logger.info("Loading cross-encoder model: %s on device: %s", self.model_name, self.device)
        try:
            self.model = CrossEncoder(self.model_name, device=self.device, max_length=self.max_length)
            self._load_time = time.time() - start_time
            self._model_loaded = True
            logger.info(
                "Cross-encoder model loaded in %.2f seconds", self._load_time
            )
        except Exception as e:
            logger.error("Failed to load cross-encoder model: %s", str(e))
            self.model = None
            self._model_loaded = False
            raise

    def is_loaded(self) -> bool:
        """Return whether the model has been loaded."""
        return self._model_loaded and self.model is not None

    def get_model_info(self) -> Dict[str, Any]:
        """Return metadata about the loaded model."""
        if not self._model_loaded:
            return {
                "model_name": self.model_name,
                "model_loaded": False,
                "error": "Model not loaded",
            }
        return {
            "model_name": self.model_name,
            "model_loaded": True,
            "device": str(self.model.device),
            "max_length": self.max_length,
            "load_time_seconds": self._load_time,
        }

    def rerank(
        self,
        query: str,
        passages: List[str],
        top_k: Optional[int] = None,
    ) -> List[Tuple[int, float]]:
        """
        Rerank passages based on query-passage relevance.

        Args:
            query: User query string.
            passages: List of passage texts to rerank.
            top_k: Number of top results to return (default: all).

        Returns:
            List of (original_index, score) tuples sorted by score descending.
            Scores are raw cross-encoder logits (higher = more relevant).
        """
        if not self._model_loaded or self.model is None:
            raise RuntimeError("Reranker model not loaded. Call load_model() first.")

        if not passages:
            return []

        # Create query-passage pairs
        pairs = [[query, passage] for passage in passages]

        # Get reranker scores
        scores = self.model.predict(pairs)

        # Create (index, score) pairs and sort by score descending
        scored_indices = [(i, float(score)) for i, score in enumerate(scores)]
        scored_indices.sort(key=lambda x: x[1], reverse=True)

        # Apply top_k
        if top_k is not None:
            scored_indices = scored_indices[:top_k]

        return scored_indices

    def rerank_results(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: Optional[int] = None,
        text_field: str = "text",
    ) -> List[Dict[str, Any]]:
        """
        Rerank a list of result dictionaries by query-passage relevance.

        Args:
            query: User query string.
            results: List of result dictionaries, each containing a text field.
            top_k: Number of top results to return.
            text_field: Key in each result dict containing the passage text.

        Returns:
            List of result dictionaries with added 'rerank_score' and
            'rerank_rank' fields, sorted by rerank score descending.
        """
        if not self._model_loaded or self.model is None:
            raise RuntimeError("Reranker model not loaded. Call load_model() first.")

        if not results:
            return []

        passages = [r.get(text_field, "") for r in results]
        scored_indices = self.rerank(query, passages, top_k=top_k)

        reranked_results = []
        for new_rank, (orig_idx, score) in enumerate(scored_indices, 1):
            result = dict(results[orig_idx])
            result["rerank_score"] = float(score)
            result["rerank_rank"] = new_rank
            result["original_rank"] = orig_idx + 1
            reranked_results.append(result)

        return reranked_results


if __name__ == "__main__":
    # Quick test
    service = RerankerService()
    try:
        service.load_model()
        print("Model info:", service.get_model_info())

        # Test reranking
        query = "What terms apply to the synthetic product?"
        passages = [
            "Synthetic product terms are described in this example passage.",
            "A separate synthetic account example describes an interest term.",
            "A synthetic card example describes a membership term.",
        ]
        results = service.rerank(query, passages, top_k=3)
        print(f"Query: {query}")
        for idx, score in results:
            print(f"  Rank: index={idx}, score={score:.4f} | {passages[idx][:80]}...")
    except Exception as e:
        print(f"Error: {e}")
