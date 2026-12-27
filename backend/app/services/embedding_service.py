"""
Embedding Service for FinBase Financial RAG System

Provides a modular service for generating embeddings using the
sentence-transformers/all-MiniLM-L6-v2 model. Supports single-text embedding,
batch document embedding, query embedding, token-length validation, and
embedding normalization.

Designed for Python 3.11 with sentence-transformers 6.3.0 on CPU.
"""

import hashlib
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sentence_transformers import SentenceTransformer
import torch


logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Modular embedding service for FinBase financial documents.

    Loads the sentence-transformers/all-MiniLM-L6-v2 model once per instance
    and provides methods for embedding single texts, batches of documents,
    and queries. All embeddings are normalized to unit length and returned
    as float32 numpy arrays.
    """

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: str = "cpu",
        batch_size: int = 32,
        normalize_embeddings: bool = True,
    ):
        """
        Initialize the embedding service.

        Args:
            model_name: Name or path of the SentenceTransformer model.
            device: Device to run the model on ('cpu' or 'cuda').
            batch_size: Default batch size for encoding.
            normalize_embeddings: Whether to L2-normalize embeddings.
        """
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.normalize_embeddings = normalize_embeddings
        self.model: Optional[SentenceTransformer] = None
        self._model_loaded = False
        self._load_time: Optional[float] = None

    def load_model(self) -> None:
        """Load the SentenceTransformer model. Loaded once per instance."""
        if self._model_loaded:
            logger.info("Model already loaded: %s", self.model_name)
            return

        start_time = time.time()
        logger.info("Loading model: %s on device: %s", self.model_name, self.device)
        self.model = SentenceTransformer(self.model_name, device=self.device)
        self._load_time = time.time() - start_time
        self._model_loaded = True
        logger.info(
            "Model loaded in %.2f seconds. Dimension: %d, Max seq length: %d",
            self._load_time,
            self.get_embedding_dimension(),
            self.get_max_seq_length(),
        )

    def get_embedding_dimension(self) -> int:
        """Return the embedding dimension of the loaded model."""
        if not self._model_loaded:
            raise RuntimeError("Model not loaded. Call load_model() first.")
        return self.model.get_embedding_dimension()

    def get_max_seq_length(self) -> int:
        """Return the maximum sequence length of the model tokenizer."""
        if not self._model_loaded:
            raise RuntimeError("Model not loaded. Call load_model() first.")
        return self.model.max_seq_length

    def get_model_info(self) -> Dict[str, Any]:
        """Return metadata about the loaded model."""
        if not self._model_loaded:
            raise RuntimeError("Model not loaded. Call load_model() first.")

        tokenizer = self.model.tokenizer
        return {
            "model_name": self.model_name,
            "model_revision": getattr(self.model, "model_revision", None),
            "embedding_dimension": self.get_embedding_dimension(),
            "max_sequence_length": self.get_max_seq_length(),
            "device": str(self.model.device),
            "normalize_embeddings": self.normalize_embeddings,
            "tokenizer_class": type(tokenizer).__name__,
            "tokenizer_max_len": getattr(tokenizer, "model_max_length", None),
            "load_time_seconds": self._load_time,
        }

    def encode_single(
        self, text: str, normalize: Optional[bool] = None
    ) -> np.ndarray:
        """
        Generate embedding for a single text string.

        Args:
            text: Input text to embed.
            normalize: Whether to L2-normalize. Uses instance default if None.

        Returns:
            Normalized float32 embedding vector of shape (embedding_dimension,).
        """
        if not self._model_loaded:
            self.load_model()

        if not text or not text.strip():
            # Return zero vector for empty text
            dim = self.get_embedding_dimension()
            return np.zeros(dim, dtype=np.float32)

        normalize_flag = self.normalize_embeddings if normalize is None else normalize
        embedding = self.model.encode(
            text,
            normalize_embeddings=normalize_flag,
            convert_to_numpy=True,
        )
        return embedding.astype(np.float32)

    def encode_batch(
        self,
        texts: List[str],
        batch_size: Optional[int] = None,
        show_progress: bool = False,
        normalize: Optional[bool] = None,
    ) -> np.ndarray:
        """
        Generate embeddings for a batch of text strings.

        Args:
            texts: List of input texts to embed.
            batch_size: Batch size for encoding. Uses instance default if None.
            show_progress: Whether to display a progress bar.
            normalize: Whether to L2-normalize. Uses instance default if None.

        Returns:
            Float32 numpy array of shape (len(texts), embedding_dimension).
        """
        if not self._model_loaded:
            self.load_model()

        if not texts:
            dim = self.get_embedding_dimension()
            return np.zeros((0, dim), dtype=np.float32)

        batch_size = self.batch_size if batch_size is None else batch_size
        normalize_flag = self.normalize_embeddings if normalize is None else normalize

        embeddings = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=show_progress,
            normalize_embeddings=normalize_flag,
            convert_to_numpy=True,
        )
        return embeddings.astype(np.float32)

    def encode_query(self, query: str) -> np.ndarray:
        """
        Generate embedding for a user query.

        Uses the same encoding as document embedding to ensure compatibility
        between query and document vectors for cosine similarity search.

        Args:
            query: User query text.

        Returns:
            Normalized float32 embedding vector.
        """
        return self.encode_single(query)

    def validate_token_lengths(
        self, texts: List[str]
    ) -> Dict[str, Any]:
        """
        Tokenize every text and measure token lengths without truncation.

        Includes required special tokens in the count. Returns detailed
        statistics about token length distribution.

        Args:
            texts: List of text strings to validate.

        Returns:
            Dictionary containing token length statistics and lists of
            chunks that exceed the model's maximum sequence length.
        """
        if not self._model_loaded:
            self.load_model()

        tokenizer = self.model.tokenizer
        max_seq_length = self.get_max_seq_length()

        token_lengths = []
        over_limit = []
        at_limit = []

        for i, text in enumerate(texts):
            # Tokenize without truncation, include special tokens
            tokens = tokenizer.encode(text, add_special_tokens=True, truncation=False)
            token_count = len(tokens)
            token_lengths.append(token_count)

            if token_count > max_seq_length:
                over_limit.append(
                    {
                        "index": i,
                        "token_count": token_count,
                        "excess": token_count - max_seq_length,
                    }
                )
            elif token_count == max_seq_length:
                at_limit.append(
                    {
                        "index": i,
                        "token_count": token_count,
                    }
                )

        token_lengths_array = np.array(token_lengths)

        stats = {
            "min_token_length": int(token_lengths_array.min()) if len(token_lengths) > 0 else 0,
            "max_token_length": int(token_lengths_array.max()) if len(token_lengths) > 0 else 0,
            "mean_token_length": float(token_lengths_array.mean()) if len(token_lengths) > 0 else 0.0,
            "median_token_length": float(np.median(token_lengths_array)) if len(token_lengths) > 0 else 0.0,
            "p95_token_length": float(np.percentile(token_lengths_array, 95)) if len(token_lengths) > 0 else 0,
            "total_texts": len(texts),
            "max_sequence_length": max_seq_length,
            "chunks_over_limit": len(over_limit),
            "chunks_at_limit": len(at_limit),
            "over_limit_details": over_limit,
            "at_limit_details": at_limit,
            "token_lengths": token_lengths,
        }

        return stats

    def compute_cosine_similarity(
        self, embedding1: np.ndarray, embedding2: np.ndarray
    ) -> float:
        """
        Compute cosine similarity between two embedding vectors.

        Args:
            embedding1: First embedding vector.
            embedding2: Second embedding vector.

        Returns:
            Cosine similarity score between -1 and 1.
        """
        norm1 = np.linalg.norm(embedding1)
        norm2 = np.linalg.norm(embedding2)
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return float(np.dot(embedding1, embedding2) / (norm1 * norm2))

    def compute_batch_similarities(
        self, query_embedding: np.ndarray, document_embeddings: np.ndarray
    ) -> np.ndarray:
        """
        Compute cosine similarities between a query embedding and multiple
        document embeddings.

        Args:
            query_embedding: Query embedding vector.
            document_embeddings: Matrix of document embeddings.

        Returns:
            Array of similarity scores.
        """
        # Both should already be normalized, so dot product = cosine similarity
        similarities = np.dot(document_embeddings, query_embedding)
        return similarities

    def get_model_metadata(self) -> Dict[str, Any]:
        """Return complete model metadata for manifest generation."""
        info = self.get_model_info()
        return {
            "model_name": info["model_name"],
            "model_revision": info["model_revision"],
            "embedding_dimension": info["embedding_dimension"],
            "max_sequence_length": info["max_sequence_length"],
            "device": info["device"],
            "normalize_embeddings": info["normalize_embeddings"],
            "tokenizer_class": info["tokenizer_class"],
            "tokenizer_max_len": info["tokenizer_max_len"],
            "load_time_seconds": info["load_time_seconds"],
        }


def compute_chunk_id(text: str, source_filename: str, page_number: int) -> str:
    """
    Generate a deterministic chunk ID from content hash.

    Args:
        text: Chunk text content.
        source_filename: Source PDF filename.
        page_number: One-based page number.

    Returns:
        Deterministic chunk ID string.
    """
    raw = f"{source_filename}_p{page_number}_{text[:100]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


if __name__ == "__main__":
    # Quick test
    service = EmbeddingService()
    service.load_model()
    print("Model info:", service.get_model_info())

    # Test single embedding
    emb = service.encode_single("What is the personal loan foreclosure charge?")
    print("Single embedding shape:", emb.shape)
    print("Single embedding norm:", float(np.linalg.norm(emb)))

    # Test batch embedding
    texts = [
        "What is the personal loan foreclosure charge?",
        "How much does early personal loan closure cost?",
        "What documents are required for KYC?",
    ]
    embs = service.encode_batch(texts, show_progress=True)
    print("Batch embedding shape:", embs.shape)

    # Test token validation
    stats = service.validate_token_lengths(texts)
    print("Token stats:", {k: v for k, v in stats.items() if k != "token_lengths" and k != "over_limit_details" and k != "at_limit_details"})

    # Test similarity
    sim = service.compute_cosine_similarity(embs[0], embs[1])
    print("Similarity (foreclosure vs early closure):", sim)
    sim2 = service.compute_cosine_similarity(embs[0], embs[2])
    print("Similarity (foreclosure vs KYC):", sim2)