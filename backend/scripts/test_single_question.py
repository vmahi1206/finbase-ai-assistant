"""
Single-Question End-to-End Integration Test for FinBase RAG Pipeline.

Tests one complete question through every pipeline stage and prints
actual answer, source citations, latency and token usage.

Usage:
    python -m backend.scripts.test_single_question
"""

import json
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.services.rag_service_factory import build_rag_service


def main():
    question = "What is the minimum fixed deposit amount?"
    print("=" * 70)
    print("FINBASE SINGLE-QUESTION INTEGRATION TEST")
    print("=" * 70)
    print(f"Question: {question}\n")

    print("Initializing services...")
    components = build_rag_service(verbose=True)
    rag_service = components["rag_service"]
    if not components["llm_service"]:
        print("FATAL: LLM service not initialized; aborting live generation test.")
        sys.exit(1)

    print("\n--- Pipeline stage verification ---")
    analysis = rag_service.financial_query_analyzer.analyze(question)
    print(f"1. Question analysis: categories={analysis.get('categories')}, amounts={analysis.get('amounts')}")

    retrieval = components["hybrid_service"].retrieve(query=question, top_k=4)
    print(f"2-3. Query embedding + hybrid retrieval: {retrieval.num_retrieved} results, "
          f"embedding={retrieval.query_embedding_latency:.3f}s, total={retrieval.total_latency:.3f}s")
    for r in retrieval.results[:3]:
        print(f"     [{r.rank}] {r.source_filename} p.{r.page_start} {r.section_number} "
              f"rrf={r.rrf_score:.4f} semantic={r.semantic_score}")

    print("\n--- Running complete RAGService.answer_question ---")
    response = rag_service.answer_question(question=question, retrieval_mode="hybrid", top_k=4)
    answer = response["answer"]
    timing = response["metadata"]["timing"]

    print(f"\nStatus:          {answer['status']}")
    print(f"Answer:          {answer['answer']}")
    print(f"Token usage:     {answer['token_usage']}")
    print(f"Citations count: {len(answer['citations'])}")
    for c in answer["citations"]:
        print(f"  - {c['source_id']}: {c['source_filename']} | pages {c['source_pages']} | "
              f"{c['section_number']} - {c['section_title']}")
    print(f"\nStage latencies (s):")
    for k, v in timing.items():
        print(f"  {k}: {v:.4f}")
    print(f"\nCitation validation: {json.dumps(response['metadata']['validation']['citation_validation'], ensure_ascii=False)}")
    print(f"Answer validation:   {json.dumps({k: v for k, v in response['metadata']['validation']['answer_validation'].items() if k != 'financial_claims'}, ensure_ascii=False)}")

    if response["metadata"].get("error"):
        print(f"\nPIPELINE ERROR: {response['metadata']['error']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
