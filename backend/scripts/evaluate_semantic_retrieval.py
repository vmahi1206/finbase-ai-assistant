"""
Semantic Retrieval Evaluation Script for FinBase Financial RAG System

Evaluates baseline semantic retrieval performance using the development question set.
Metrics: Hit Rate@K, Precision@K, Recall@K, MRR, Source document accuracy,
Source page accuracy, Evidence coverage, Retrieval latency.

Usage:
    python backend/scripts/evaluate_semantic_retrieval.py [--top-k-values K1,K2,...] [--questions-path PATH]
"""

import argparse
import json
import sys
import time
from pathlib import Path
from collections import defaultdict

import numpy as np

# Add project root to path
project_root = Path.cwd()
sys.path.insert(0, str(project_root / "backend"))

from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStoreService
from app.services.retrieval_service import RetrievalService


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


def evaluate_retrieval(
    questions_path: Path = DEFAULT_QUESTIONS_PATH,
    embeddings_dir: Path = DEFAULT_EMBEDDINGS_DIR,
    persistence_dir: Path = DEFAULT_PERSISTENCE_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    top_k_values: list = None,
) -> dict:
    """
    Evaluate baseline semantic retrieval performance.

    Args:
        questions_path: Path to evaluation questions JSONL file.
        embeddings_dir: Directory containing embedding files.
        persistence_dir: Directory for persistent ChromaDB storage.
        collection_name: Name of the ChromaDB collection.
        top_k_values: List of K values to evaluate.

    Returns:
        Dictionary with evaluation results.
    """
    if top_k_values is None:
        top_k_values = DEFAULT_TOP_K_VALUES

    print("=" * 70)
    print("SEMANTIC RETRIEVAL EVALUATION")
    print("=" * 70)

    # Load questions
    print(f"\nLoading questions from {questions_path}...")
    questions = load_questions(questions_path)
    print(f"  Loaded {len(questions)} questions")

    # Count question types
    qtypes = defaultdict(int)
    for q in questions:
        qtypes[q.get("question_type", "unknown")] += 1
    print(f"  Question types: {dict(qtypes)}")

    answerable = [q for q in questions if q.get("answerable", False)]
    unanswerable = [q for q in questions if not q.get("answerable", False)]
    print(f"  Answerable: {len(answerable)}, Unanswerable: {len(unanswerable)}")

    # Initialize services
    print("\nInitializing services...")
    emb_svc = EmbeddingService()
    emb_svc.load_model()

    vs = VectorStoreService(
        persistence_directory=persistence_dir,
        collection_name=collection_name,
    )
    vs.initialize()

    svc = RetrievalService(emb_svc, vs, default_top_k=max(top_k_values))

    # Evaluate each Top-K value
    all_k_results = []

    for k in top_k_values:
        print(f"\n--- Evaluating Top-K = {k} ---")

        hit_count = 0
        precision_sum = 0.0
        recall_sum = 0.0
        rr_sum = 0.0
        source_doc_correct = 0
        source_page_correct = 0
        evidence_coverage_count = 0
        latencies = []

        answerable_hit_count = 0
        answerable_total = 0

        for q in questions:
            q_start = time.time()
            response = svc.retrieve(q["question"], top_k=k)
            q_latency = time.time() - q_start
            latencies.append(q_latency)

            retrieved_ids = [r.chunk_id for r in response.results]
            retrieved_sources = [r.source_filename for r in response.results]
            retrieved_pages = [r.page_start for r in response.results if r.page_start is not None]

            if q.get("answerable", False):
                answerable_total += 1

                # Expected source
                expected_source = q.get("expected_source_filename", "")
                expected_page = q.get("expected_source_pages", [])
                expected_section = q.get("expected_section", "")

                # Hit Rate: Is expected source in retrieved results?
                if expected_source in retrieved_sources:
                    hit_count += 1
                    answerable_hit_count += 1

                # Precision@K: Fraction of retrieved chunks from expected source
                expected_source_count = sum(1 for s in retrieved_sources if s == expected_source)
                precision_at_k = expected_source_count / k if k > 0 else 0.0
                precision_sum += precision_at_k

                # Recall@K: Did we retrieve the expected source?
                recall_at_k = 1.0 if expected_source in retrieved_sources else 0.0
                recall_sum += recall_at_k

                # MRR: Rank of first relevant result
                rr = 0.0
                for i, r in enumerate(response.results):
                    if r.source_filename == expected_source:
                        rr = 1.0 / (i + 1)
                        break
                rr_sum += rr

                # Source document accuracy
                if expected_source in retrieved_sources:
                    source_doc_correct += 1

                # Source page accuracy: Is expected page in retrieved pages?
                if expected_page and any(p in expected_page for p in retrieved_pages if p is not None):
                    source_page_correct += 1

                # Evidence coverage: Does the retrieved text contain key evidence?
                expected_evidence = q.get("supporting_evidence", "")
                evidence_found = False
                for r in response.results:
                    if expected_evidence.lower() in r.text.lower():
                        evidence_found = True
                        break
                if evidence_found:
                    evidence_coverage_count += 1

        # Calculate metrics for this K
        n_answerable = len(answerable)
        n_total = len(questions)

        hit_rate = hit_count / n_total if n_total > 0 else 0.0
        precision = precision_sum / n_total if n_total > 0 else 0.0
        recall = recall_sum / n_total if n_total > 0 else 0.0
        mrr = rr_sum / n_total if n_total > 0 else 0.0
        source_doc_acc = source_doc_correct / n_total if n_total > 0 else 0.0
        source_page_acc = source_page_correct / n_total if n_total > 0 else 0.0
        evidence_cov = evidence_coverage_count / n_total if n_total > 0 else 0.0

        # Answerable-only metrics
        answerable_hit_rate = answerable_hit_count / answerable_total if answerable_total > 0 else 0.0

        # Latency stats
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
            "answerable_hit_rate": answerable_hit_rate,
            "avg_latency": avg_latency,
            "median_latency": median_latency,
            "p95_latency": p95_latency,
            "total_questions": n_total,
            "answerable_questions": answerable_total,
            "unanswerable_questions": len(unanswerable),
        }
        all_k_results.append(result_k)

        print(f"  Hit Rate@{k}: {hit_rate:.3f}")
        print(f"  Precision@{k}: {precision:.3f}")
        print(f"  Recall@{k}: {recall:.3f}")
        print(f"  MRR@{k}: {mrr:.3f}")
        print(f"  Source Doc Accuracy@{k}: {source_doc_acc:.3f}")
        print(f"  Source Page Accuracy@{k}: {source_page_acc:.3f}")
        print(f"  Evidence Coverage@{k}: {evidence_cov:.3f}")
        print(f"  Answerable Hit Rate@{k}: {answerable_hit_rate:.3f}")
        print(f"  Avg Latency: {avg_latency:.3f}s, Median: {median_latency:.3f}s, P95: {p95_latency:.3f}s")

    # Unanswerable question analysis
    print("\n--- Unanswerable Question Analysis ---")
    unanswerable_max_sims = []
    for q in unanswerable:
        response = svc.retrieve(q["question"], top_k=5)
        if response.results:
            max_sim = max(r.similarity_score for r in response.results)
            unanswerable_max_sims.append(max_sim)
            print(f"  Q: {q['question'][:60]}... Max sim: {max_sim:.4f}")
        else:
            unanswerable_max_sims.append(0.0)
            print(f"  Q: {q['question'][:60]}... No results")

    if unanswerable_max_sims:
        print(f"  Avg max similarity for unanswerable: {np.mean(unanswerable_max_sims):.4f}")
        print(f"  Max max similarity for unanswerable: {np.max(unanswerable_max_sims):.4f}")

    # Final summary
    print("\n" + "=" * 70)
    print("EVALUATION SUMMARY")
    print("=" * 70)
    for r in all_k_results:
        print(f"\nK={r['k']}:")
        print(f"  Hit Rate: {r['hit_rate']:.3f}")
        print(f"  Precision: {r['precision']:.3f}")
        print(f"  Recall: {r['recall']:.3f}")
        print(f"  MRR: {r['mrr']:.3f}")
        print(f"  Source Doc Accuracy: {r['source_document_accuracy']:.3f}")
        print(f"  Source Page Accuracy: {r['source_page_accuracy']:.3f}")
        print(f"  Evidence Coverage: {r['evidence_coverage']:.3f}")
        print(f"  Answerable Hit Rate: {r['answerable_hit_rate']:.3f}")
        print(f"  Avg Latency: {r['avg_latency']:.3f}s")

    # Save results
    results_path = Path("backend/evaluation/semantic_retrieval_results.json")
    results_path.parent.mkdir(parents=True, exist_ok=True)

    final_results = {
        "evaluation_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "questions_path": str(questions_path),
        "total_questions": len(questions),
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "top_k_values": top_k_values,
        "results_by_k": all_k_results,
        "unanswerable_analysis": {
            "count": len(unanswerable),
            "max_similarities": unanswerable_max_sims,
            "avg_max_similarity": float(np.mean(unanswerable_max_sims)) if unanswerable_max_sims else 0.0,
            "max_max_similarity": float(np.max(unanswerable_max_sims)) if unanswerable_max_sims else 0.0,
        },
    }

    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to {results_path}")

    return final_results


def main():
    parser = argparse.ArgumentParser(description="FinBase Semantic Retrieval Evaluation")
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
    args = parser.parse_args()

    top_k_values = [int(x.strip()) for x in args.top_k_values.split(",")]

    evaluate_retrieval(
        questions_path=Path(args.questions_path),
        embeddings_dir=Path(args.embeddings_dir),
        persistence_dir=Path(args.persistence_dir),
        collection_name=args.collection_name,
        top_k_values=top_k_values,
    )


if __name__ == "__main__":
    main()
