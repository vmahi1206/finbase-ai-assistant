"""
Hybrid Retrieval Evaluation Script for FinBase Financial RAG System

Evaluates hybrid retrieval (semantic + BM25 + RRF + optional reranking)
against the development question set using corrected evaluation methodology.

Usage:
    python backend/scripts/evaluate_hybrid_retrieval.py [--config MODE] [--top-k-values K1,K2,...]

Configuration modes:
    semantic    - Vector search only
    bm25        - Keyword search only
    hybrid      - Vector + BM25 with RRF
    hybrid_reranked - Hybrid + cross-encoder reranking
    hybrid_reranked_expanded - Hybrid + reranking + dedup + context expansion
"""

import argparse
import json
import sys
import time
from pathlib import Path
from collections import defaultdict
from typing import Optional
import statistics
import numpy as np

# Add project root to path
project_root = Path.cwd()
sys.path.insert(0, str(project_root / "backend"))

from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStoreService
from app.services.bm25_service import BM25Service
from app.services.hybrid_retrieval_service import HybridRetrievalService
from app.services.reranker_service import RerankerService
from app.core.retrieval_config import RetrievalConfig, get_config, RETRIEVAL_PRESETS


# Default paths
DEFAULT_QUESTIONS_PATH = Path("backend/evaluation/retrieval_dev_questions.jsonl")
DEFAULT_EMBEDDINGS_DIR = Path("backend/data/embeddings")
DEFAULT_PERSISTENCE_DIR = Path("backend/vector_store")
DEFAULT_COLLECTION_NAME = "finbase_financial_kb"
DEFAULT_TOP_K_VALUES = [1, 3, 4, 5, 10]


def load_questions(path: Path) -> list:
    """Load evaluation questions from JSONL file."""
    questions = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                questions.append(json.loads(line))
    return questions


def load_metadata(embeddings_dir: Path) -> list:
    """Load embedding metadata from JSONL file."""
    metadata_path = embeddings_dir / "embedding_metadata.jsonl"
    metadata = []
    with open(metadata_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                metadata.append(json.loads(line))
    return metadata


def load_embeddings(embeddings_dir: Path) -> np.ndarray:
    """Load embedding matrix from .npy file."""
    return np.load(embeddings_dir / "embeddings.npy")


def compute_cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def evaluate_retrieval_config(
    questions: list,
    emb_svc: EmbeddingService,
    vs: VectorStoreService,
    bm25_svc: BM25Service,
    retriever: HybridRetrievalService,
    config_name: str,
    config: RetrievalConfig,
    top_k_values: list,
) -> dict:
    """
    Evaluate a single retrieval configuration.

    Args:
        questions: List of evaluation questions.
        emb_svc: EmbeddingService instance.
        vs: VectorStoreService instance.
        bm25_svc: BM25Service instance.
        retriever: HybridRetrievalService instance.
        config_name: Name of configuration.
        config: RetrievalConfig instance.
        top_k_values: List of K values to evaluate.

    Returns:
        Dictionary with evaluation results for this configuration.
    """
    results_by_k = []

    for k in top_k_values:
        hit_count = 0
        precision_sum = 0.0
        recall_sum = 0.0
        rr_sum = 0.0
        source_doc_correct = 0
        source_page_correct = 0
        evidence_coverage_count = 0
        complete_evidence_count = 0
        latencies = []

        answerable_hit_count = 0
        answerable_total = 0

        for q in questions:
            q_start = time.time()
            response = retriever.retrieve(
                q["question"],
                top_k=k,
                category_filter=config.category_filter,
                source_filename_filter=config.source_filename_filter,
                content_type_filter=config.content_type_filter,
                similarity_threshold=config.similarity_threshold,
                enable_threshold_filter=config.enable_threshold_filter,
            )
            q_latency = time.time() - q_start
            latencies.append(q_latency)

            if q.get("answerable", False):
                answerable_total += 1

                expected_source = q.get("expected_source_filename", "")
                expected_pages = q.get("expected_source_pages", [])
                expected_evidence = q.get("supporting_evidence", "")

                retrieved_sources = [r.source_filename for r in response.results]
                source_found = expected_source in retrieved_sources
                if source_found:
                    hit_count += 1
                    answerable_hit_count += 1

                expected_source_count = sum(
                    1 for s in retrieved_sources if s == expected_source
                )
                precision_at_k = expected_source_count / k if k > 0 else 0.0
                precision_sum += precision_at_k

                recall_at_k = 1.0 if source_found else 0.0
                recall_sum += recall_at_k

                rr = 0.0
                for i, r in enumerate(response.results):
                    if r.source_filename == expected_source:
                        rr = 1.0 / (i + 1)
                        break
                rr_sum += rr

                if source_found:
                    source_doc_correct += 1

                retrieved_pages = [
                    c.page_start
                    for c in response.results
                    if c.page_start is not None
                ]
                page_found = any(
                    p in retrieved_pages for p in expected_pages if p is not None
                )
                if page_found:
                    source_page_correct += 1

                evidence_found = False
                for c in response.results:
                    if expected_evidence.lower() in c.text.lower():
                        evidence_found = True
                        break
                if evidence_found:
                    evidence_coverage_count += 1

        n_answerable = len([q for q in questions if q.get("answerable", False)])
        n_total = len(questions)

        hit_rate = hit_count / n_answerable if answerable_total > 0 else 0.0
        precision = precision_sum / n_answerable if answerable_total > 0 else 0.0
        recall = recall_sum / n_answerable if answerable_total > 0 else 0.0
        mrr = rr_sum / n_answerable if answerable_total > 0 else 0.0
        source_doc_acc = source_doc_correct / n_answerable if answerable_total > 0 else 0.0
        source_page_acc = source_page_correct / n_answerable if answerable_total > 0 else 0.0
        evidence_cov = evidence_coverage_count / n_answerable if answerable_total > 0 else 0.0

        latencies_arr = np.array(latencies)
        avg_latency = float(latencies_arr.mean())
        median_latency = float(np.median(latencies_arr))
        p95_latency = float(np.percentile(latencies_arr, 95))

        result_k = {
            "k": k,
            "hit_rate": hit_rate,
            "precision": precision,
            "recall": recall,
            "mrr": mrr,
            "source_document_accuracy": source_doc_acc,
            "source_page_accuracy": source_page_acc,
            "evidence_coverage": evidence_cov,
            "answerable_hit_rate": answerable_hit_count / answerable_total if answerable_total > 0 else 0.0,
            "answerable_total": answerable_total,
            "total_questions": n_total,
            "avg_latency": avg_latency,
            "median_latency": median_latency,
            "p95_latency": p95_latency,
        }
        results_by_k.append(result_k)

    return results_by_k


def main():
    parser = argparse.ArgumentParser(description="FinBase Hybrid Retrieval Evaluation")
    parser.add_argument(
        "--questions-path", type=str, default=str(DEFAULT_QUESTIONS_PATH),
        help="Path to evaluation questions JSONL file",
    )
    parser.add_argument(
        "--embeddings-dir", type=str, default=str(DEFAULT_EMBEDDINGS_DIR),
        help="Directory containing embedding files",
    )
    parser.add_argument(
        "--persistence-dir", type=str, default=str(DEFAULT_PERSISTENCE_DIR),
        help="Directory for persistent ChromaDB storage",
    )
    parser.add_argument(
        "--collection-name", type=str, default=DEFAULT_COLLECTION_NAME,
        help="Name of the ChromaDB collection",
    )
    parser.add_argument(
        "--top-k-values", type=str, default="1,3,4,5,10",
        help="Comma-separated list of K values to evaluate",
    )
    parser.add_argument(
        "--config", type=str, default="all",
        help="Configuration to evaluate: semantic, bm25, hybrid, hybrid_reranked, hybrid_reranked_expanded, or all",
    )
    args = parser.parse_args()

    top_k_values = [int(x.strip()) for x in args.top_k_values.split(",")]

    print("=" * 70)
    print("HYBRID RETRIEVAL EVALUATION")
    print("=" * 70)

    # Load questions
    print(f"\nLoading questions from {args.questions_path}...")
    questions = load_questions(args.questions_path)
    print(f"  Loaded {len(questions)} questions")

    answerable = [q for q in questions if q.get("answerable", False)]
    unanswerable = [q for q in questions if not q.get("answerable", False)]
    print(f"  Answerable: {len(answerable)}, Unanswerable: {len(unanswerable)}")

    # Load embeddings and metadata
    print(f"\nLoading embeddings from {args.embeddings_dir}...")
    embeddings = load_embeddings(DEFAULT_EMBEDDINGS_DIR)
    metadata = load_metadata(DEFAULT_EMBEDDINGS_DIR)
    print(f"  Embeddings: {embeddings.shape}")
    print(f"  Metadata records: {len(metadata)}")

    # Initialize services
    print("\nInitializing services...")
    emb_svc = EmbeddingService()
    emb_svc.load_model()

    vs = VectorStoreService(
        persistence_directory=args.persistence_dir,
        collection_name=args.collection_name,
    )
    vs.initialize()

    bm25_svc = BM25Service()
    # Index all documents from metadata
    bm25_docs = []
    bm25_ids = []
    bm25_metadatas = []
    for m in metadata:
        bm25_docs.append(m.get("embedding_text", "") or m.get("original_text", ""))
        bm25_ids.append(m.get("chunk_id", ""))
        bm25_metadatas.append(m)
    bm25_svc.index(bm25_ids, bm25_docs, bm25_metadatas)
    print(f"  BM25 index built with {len(bm25_docs)} documents")

    # Initialize reranker
    reranker = None
    try:
        reranker = RerankerService()
        reranker.load_model()
        print(f"  Reranker loaded: {reranker.get_model_info()['model_name']}")
    except Exception as e:
        print(f"  Reranker not available: {e}")
        reranker = None

    # Determine configurations to evaluate
    if args.config == "all":
        configs_to_eval = list(RETRIEVAL_PRESETS.keys())
    else:
        configs_to_eval = [args.config]

    print(f"\nConfigurations to evaluate: {configs_to_eval}")

    all_config_results = {}

    for config_name in configs_to_eval:
        print(f"\n{'='*70}")
        print(f"Evaluating configuration: {config_name}")
        print(f"{'='*70}")

        config = get_config(config_name)

        # Create hybrid retrieval service
        hs = HybridRetrievalService(
            emb_svc, vs, bm25_svc,
            default_top_k=max(top_k_values),
            default_threshold=None,
            enable_threshold=False,
            semantic_candidate_count=config.semantic_candidate_count,
            bm25_candidate_count=config.bm25_candidate_count,
            rrf_constant=config.rrf_constant,
            semantic_weight=config.semantic_weight,
            keyword_weight=config.keyword_weight,
        )

        # Attach reranker if configured
        if config.enable_reranking and reranker:
            hs.reranker = reranker

        results = evaluate_retrieval_config(
            questions, emb_svc, vs, bm25_svc, hs,
            config_name, config, top_k_values
        )

        all_config_results[config_name] = results

        # Print summary for this config
        print(f"\n  Summary for {config_name}:")
        for r in results:
            print(f"  K={r['k']}: Hit={r['hit_rate']:.3f}, Prec={r['precision']:.3f}, "
                  f"Recall={r['recall']:.3f}, MRR={r['mrr']:.3f}, "
                  f"SrcDoc={r['source_document_accuracy']:.3f}, "
                  f"SrcPage={r['source_page_accuracy']:.3f}, "
                  f"Evidence={r['evidence_coverage']:.3f}")

    # Save results
    results_path = Path("backend/evaluation/hybrid_retrieval_results.json")
    results_path.parent.mkdir(parents=True, exist_ok=True)

    final_results = {
        "evaluation_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "questions_path": str(args.questions_path),
        "total_questions": len(questions),
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "top_k_values": top_k_values,
        "configurations_evaluated": list(all_config_results.keys()),
        "results_by_configuration": all_config_results,
    }

    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to {results_path}")

    return final_results


if __name__ == "__main__":
    main()
