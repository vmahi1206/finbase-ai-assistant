"""
Similarity Threshold Calibration for FinBase Financial RAG System

Compares candidate similarity thresholds (0.20, 0.30, 0.40, 0.50, 0.60, 0.70)
using development questions to measure:
- Answerable question evidence retention
- Unanswerable question false acceptance
- Number of retained chunks
- Retrieval recall trade-offs

Usage:
    python backend/scripts/evaluate_threshold_calibration.py [--questions-path PATH]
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
DEFAULT_THRESHOLDS = [0.20, 0.30, 0.40, 0.50, 0.60, 0.70]


def load_questions(path: Path) -> list:
    """Load evaluation questions from JSONL file."""
    questions = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                questions.append(json.loads(line))
    return questions


def evaluate_thresholds(
    questions_path: Path = DEFAULT_QUESTIONS_PATH,
    embeddings_dir: Path = DEFAULT_EMBEDDINGS_DIR,
    persistence_dir: Path = DEFAULT_PERSISTENCE_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    thresholds: list = None,
) -> dict:
    """
    Evaluate similarity threshold calibration using development questions.

    Args:
        questions_path: Path to evaluation questions JSONL file.
        embeddings_dir: Directory containing embedding files.
        persistence_dir: Directory for persistent ChromaDB storage.
        collection_name: Name of the ChromaDB collection.
        thresholds: List of similarity thresholds to evaluate.

    Returns:
        Dictionary with threshold calibration results.
    """
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS

    print("=" * 70)
    print("SIMILARITY THRESHOLD CALIBRATION")
    print("=" * 70)

    # Load questions
    print(f"\nLoading questions from {questions_path}...")
    questions = load_questions(questions_path)
    print(f"  Loaded {len(questions)} questions")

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

    svc = RetrievalService(emb_svc, vs, default_top_k=10)

    # Evaluate each threshold
    print("\nEvaluating thresholds...")
    threshold_results = []

    for threshold in thresholds:
        print(f"\n--- Threshold = {threshold} ---")

        answerable_retained = 0
        answerable_total = len(answerable)
        unanswerable_false_accept = 0
        unanswerable_total = len(unanswerable)
        total_chunks_retrieved = 0
        chunks_per_query = []

        for q in questions:
            response = svc.retrieve(
                q["question"],
                top_k=10,
                similarity_threshold=threshold,
                enable_threshold_filter=True,
            )

            total_chunks_retrieved += response.num_retrieved
            chunks_per_query.append(response.num_retrieved)

            if q.get("answerable", False):
                # Check if expected source is retained
                expected_source = q.get("expected_source_filename", "")
                retrieved_sources = [r.source_filename for r in response.results]
                if expected_source in retrieved_sources:
                    answerable_retained += 1
            else:
                # Unanswerable question - any result is a false acceptance
                if response.num_retrieved > 0:
                    unanswerable_false_accept += 1

        # Calculate metrics
        answerable_retention = answerable_retained / answerable_total if answerable_total > 0 else 0.0
        false_accept_rate = unanswerable_false_accept / unanswerable_total if unanswerable_total > 0 else 0.0
        avg_chunks_per_query = total_chunks_retrieved / len(questions) if len(questions) > 0 else 0.0

        result = {
            "threshold": threshold,
            "answerable_retention": answerable_retention,
            "answerable_retained": answerable_retained,
            "answerable_total": answerable_total,
            "false_accept_rate": false_accept_rate,
            "false_accept_count": unanswerable_false_accept,
            "unanswerable_total": unanswerable_total,
            "avg_chunks_per_query": avg_chunks_per_query,
            "total_chunks_retrieved": total_chunks_retrieved,
        }
        threshold_results.append(result)

        print(f"  Answerable retention: {answerable_retention:.3f} ({answerable_retained}/{answerable_total})")
        print(f"  False accept rate: {false_accept_rate:.3f} ({unanswerable_false_accept}/{unanswerable_total})")
        print(f"  Avg chunks per query: {avg_chunks_per_query:.2f}")

    # Analysis
    print("\n" + "=" * 70)
    print("THRESHOLD CALIBRATION ANALYSIS")
    print("=" * 70)

    # Find best threshold balancing retention and false acceptance
    best_threshold = None
    best_score = -1.0

    for r in threshold_results:
        # F1-like balance between retention and (1 - false_accept)
        retention = r["answerable_retention"]
        fa_rate = r["false_accept_rate"]
        balance = 2 * retention * (1 - fa_rate) / (retention + (1 - fa_rate)) if (retention + (1 - fa_rate)) > 0 else 0.0
        if balance > best_score:
            best_score = balance
            best_threshold = r["threshold"]

    print(f"\nRecommended threshold: {best_threshold} (balance score: {best_score:.3f})")
    print("\nThreshold | Answerable Retention | False Accept Rate | Avg Chunks/Query")
    print("-" * 75)
    for r in threshold_results:
        print(f"  {r['threshold']:6.2f} | {r['answerable_retention']:18.3f} | {r['false_accept_rate']:17.3f} | {r['avg_chunks_per_query']:15.2f}")

    # Overlap analysis
    print("\nOverlap analysis:")
    print(f"  Answerable questions: {answerable_total}")
    print(f"  Unanswerable questions: {unanswerable_total}")
    print(f"  Best threshold: {best_threshold}")
    print(f"  At best threshold: retention={best_threshold and next((r['answerable_retention'] for r in threshold_results if r['threshold'] == best_threshold), 0):.3f}, "
          f"false_accept={best_threshold and next((r['false_accept_rate'] for r in threshold_results if r['threshold'] == best_threshold), 0):.3f}")

    # Save results
    results_path = Path("backend/evaluation/threshold_calibration_results.json")
    results_path.parent.mkdir(parents=True, exist_ok=True)

    final_results = {
        "evaluation_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "questions_path": str(questions_path),
        "total_questions": len(questions),
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "thresholds_evaluated": thresholds,
        "results_by_threshold": threshold_results,
        "recommended_threshold": best_threshold,
        "recommended_threshold_score": best_score,
        "key_findings": [
            f"Answerable retention ranges from {min(r['answerable_retention'] for r in threshold_results):.3f} to {max(r['answerable_retention'] for r in threshold_results):.3f}",
            f"False accept rate ranges from {min(r['false_accept_rate'] for r in threshold_results):.3f} to {max(r['false_accept_rate'] for r in threshold_results):.3f}",
            f"Recommended threshold: {best_threshold}",
        ],
    }

    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to {results_path}")

    return final_results


def main():
    parser = argparse.ArgumentParser(description="FinBase Similarity Threshold Calibration")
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
        "--thresholds", type=str, default="0.20,0.30,0.40,0.50,0.60,0.70",
        help="Comma-separated list of thresholds to evaluate",
    )
    args = parser.parse_args()

    thresholds = [float(x.strip()) for x in args.thresholds.split(",")]

    evaluate_thresholds(
        questions_path=Path(args.questions_path),
        embeddings_dir=Path(args.embeddings_dir),
        persistence_dir=Path(args.persistence_dir),
        collection_name=args.collection_name,
        thresholds=thresholds,
    )


if __name__ == "__main__":
    main()
