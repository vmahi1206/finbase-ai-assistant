"""
Vector Store Service for FinBase Financial RAG System

Provides a modular service for managing a persistent ChromaDB vector database
using precomputed embeddings from sentence-transformers/all-MiniLM-L6-v2.

Uses ChromaDB PersistentClient with explicit embedding functions disabled
(to avoid ChromaDB silently using its own default embedding model).

Designed for Python 3.11 with chromadb 1.5.9.
"""

import hashlib
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import chromadb.errors
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings


logger = logging.getLogger(__name__)


class VectorStoreService:
    """
    Modular vector store service for FinBase financial documents.

    Uses ChromaDB PersistentClient with cosine distance metric and
    precomputed embeddings (no embedding function configured).
    """

    def __init__(
        self,
        persistence_directory: Union[str, Path] = "backend/vector_store",
        collection_name: str = "finbase_financial_kb",
        distance_metric: str = "cosine",
        expected_dimension: int = 384,
    ):
        """
        Initialize the vector store service.

        Args:
            persistence_directory: Directory for persistent ChromaDB storage.
            collection_name: Name of the ChromaDB collection.
            distance_metric: Distance metric ('cosine', 'l2', 'ip').
            expected_dimension: Expected embedding dimension (384 for all-MiniLM-L6-v2).
        """
        self.persistence_directory = Path(persistence_directory)
        self.collection_name = collection_name
        self.distance_metric = distance_metric
        self.expected_dimension = expected_dimension
        self.client: Optional[chromadb.PersistentClient] = None
        self.collection: Optional[Collection] = None
        self._initialized = False

    def initialize(self) -> None:
        """
        Initialize the persistent ChromaDB client and create/load collection.

        Uses an embedding function of None to ensure ChromaDB does not
        silently use its own default embedding model. All embeddings must
        be provided explicitly.
        """
        if self._initialized:
            logger.info("Vector store already initialized")
            return

        self.persistence_directory.mkdir(parents=True, exist_ok=True)

        logger.info("Initializing ChromaDB PersistentClient at %s", self.persistence_directory)
        self.client = chromadb.PersistentClient(
            path=str(self.persistence_directory),
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=False,
            ),
        )

        # Get or create collection with explicit embedding_function=None
        # This prevents ChromaDB from using its own default embedding model
        try:
            self.collection = self.client.get_collection(
                name=self.collection_name,
                embedding_function=None,
            )
            logger.info("Loaded existing collection: %s", self.collection_name)
        except (ValueError, chromadb.errors.NotFoundError):
            # Collection does not exist, create it
            self.collection = self.client.create_collection(
                name=self.collection_name,
                embedding_function=None,
                metadata={
                    "hnsw:space": self.distance_metric,
                    "dimension": str(self.expected_dimension),
                },
            )
            logger.info("Created new collection: %s", self.collection_name)

        self._initialized = True

    def add_embeddings(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        batch_size: int = 100,
    ) -> None:
        """
        Add or upsert precomputed embeddings into the collection.

        Args:
            ids: Unique chunk IDs for each record.
            embeddings: Precomputed embedding vectors (float32).
            documents: Original text content for each record.
            metadatas: Metadata dictionaries for each record.
            batch_size: Number of records to insert per batch.
        """
        if not self._initialized:
            self.initialize()

        if self.collection is None:
            raise RuntimeError("Collection not initialized")

        total = len(ids)
        logger.info("Adding %d embeddings to collection (batch_size=%d)", total, batch_size)

        for i in range(0, total, batch_size):
            batch_ids = ids[i : i + batch_size]
            batch_embeddings = embeddings[i : i + batch_size]
            batch_documents = documents[i : i + batch_size]
            batch_metadatas = metadatas[i : i + batch_size]

            self.collection.add(
                ids=batch_ids,
                embeddings=batch_embeddings,
                documents=batch_documents,
                metadatas=batch_metadatas,
            )
            logger.info("  Added batch %d-%d of %d", i + 1, min(i + batch_size, total), total)

        logger.info("All %d embeddings added to collection", total)

    def get_collection_info(self) -> Dict[str, Any]:
        """
        Return information about the current collection.

        Returns:
            Dictionary with collection name, count, and metadata.
        """
        if not self._initialized or self.collection is None:
            raise RuntimeError("Collection not initialized")

        count = self.collection.count()
        return {
            "name": self.collection_name,
            "count": count,
            "metadata": self.collection.metadata,
            "distance_metric": self.distance_metric,
            "expected_dimension": self.expected_dimension,
        }

    def query(
        self,
        query_embedding: List[float],
        n_results: int = 4,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Query the collection using a precomputed query embedding.

        Args:
            query_embedding: Precomputed query embedding vector.
            n_results: Number of results to return.
            where: Metadata filter dictionary.
            where_document: Document content filter dictionary.

        Returns:
            Dictionary with query results including IDs, distances, documents,
            and metadatas.
        """
        if not self._initialized or self.collection is None:
            raise RuntimeError("Collection not initialized")

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
            where_document=where_document,
            include=["documents", "metadatas", "distances"],
        )

        return results

    def get_by_ids(self, ids: List[str]) -> Dict[str, Any]:
        """
        Fetch records by their chunk IDs.

        Args:
            ids: List of chunk IDs to fetch.

        Returns:
            Dictionary with fetched records.
        """
        if not self._initialized or self.collection is None:
            raise RuntimeError("Collection not initialized")

        return self.collection.get(
            ids=ids,
            include=["documents", "metadatas", "embeddings"],
        )

    def validate_integrity(self) -> Dict[str, Any]:
        """
        Validate collection integrity.

        Returns:
            Dictionary with validation results including count, ID uniqueness,
            and dimension consistency.
        """
        if not self._initialized or self.collection is None:
            raise RuntimeError("Collection not initialized")

        count = self.collection.count()
        all_data = self.collection.get(include=["embeddings", "metadatas", "documents"])

        ids = all_data["ids"]
        embeddings = all_data["embeddings"]
        metadatas = all_data["metadatas"]

        # Check ID uniqueness
        unique_ids = set(ids)
        id_unique = len(unique_ids) == len(ids)

        # Check embedding dimensions
        dims_ok = all(len(e) == self.expected_dimension for e in embeddings)

        # Check metadata consistency
        meta_complete = all(
            m is not None and "chunk_id" in m and "category" in m
            for m in metadatas
        )

        return {
            "count": count,
            "id_unique": id_unique,
            "dimensions_consistent": dims_ok,
            "metadata_complete": meta_complete,
            "expected_dimension": self.expected_dimension,
        }

    def reset_collection(self) -> None:
        """
        Reset (delete and recreate) the collection.

        Use with caution - this deletes all stored records.
        """
        if not self._initialized:
            self.initialize()

        if self.collection is not None:
            self.client.delete_collection(name=self.collection_name)
            logger.info("Deleted collection: %s", self.collection_name)

        self.collection = self.client.create_collection(
            name=self.collection_name,
            embedding_function=None,
            metadata={
                "hnsw:space": self.distance_metric,
                "dimension": str(self.expected_dimension),
            },
        )
        logger.info("Recreated collection: %s", self.collection_name)


def compute_collection_hash(ids: List[str], embeddings: List[List[float]]) -> str:
    """
    Compute a deterministic hash for the collection contents.

    Args:
        ids: List of chunk IDs.
        embeddings: List of embedding vectors.

    Returns:
        SHA-256 hash string.
    """
    import struct

    sha = hashlib.sha256()
    for cid, emb in zip(ids, embeddings):
        sha.update(cid.encode("utf-8"))
        sha.update(str(len(emb)).encode("utf-8"))
        sha.update(struct.pack(f"{len(emb)}f", *emb))
    return sha.hexdigest()


if __name__ == "__main__":
    # Quick test
    store = VectorStoreService()
    store.initialize()
    info = store.get_collection_info()
    print("Collection info:", info)
    validation = store.validate_integrity()
    print("Validation:", validation)
