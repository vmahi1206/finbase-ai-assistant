"""
RAG Evaluation Script for FinBase Financial Customer Support Assistant

Evaluates the complete RAG pipeline using all 32 development questions.
Individual failures are recorded without aborting the run. Execution success
is reported separately from financial answer correctness.

Usage:
    python -m backend.scripts.evaluate_rag_pipeline
"""

import argparse
import json
import sys
import time
from pathlib import Path

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.services.rag_service_factory import build_rag_service


DEFAULT_QUESTIONS_PATH = Path("backend/evaluation/retrieval_dev_questions.jsonl")
DEFAULT_OUTPUT_PATH = Path("backend/evaluation/rag_smoke_test_results.json")


def load_questions(path: Path) -> list:
    questions = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                questions.append(json.loads(line))
    return questions


def evaluate_question(rag_service, question: dict) -> dict:
    """Evaluate one question; record failures instead of raising."""
    question_text = question.get("question", "")
    question_id = question.get("question_id", "")
    answerable = question.get("answerable", False)
    expected_summary = question.get("expected_answer_summary", "")
    expected_source = question.get("expected_source_filename", "")
    expected_pages = question.get("expected_source_pages", [])
    expected_section = question.get("expected_section", "")
    supporting_evidence = question.get("supporting_evidence", "")

    base = {
        "question_id": question_id,
        "question": question_text,
        "category": question.get("category", ""),
        "question_type": question.get("question_type", ""),
        "answerable": answerable,
        "expected_answer_summary": expected_summary,
        "expected_source": expected_source,
        "expected_pages": expected_pages,
        "expected_section": expected_section,
        "supporting_evidence": supporting_evidence,
        "execution_success": False,
        "execution_error": None,
        "answer_correct": False,
        "correctness_method": "keyword_overlap_with_expected_answer_summary",
        "answer_status": "error",
        "actual_answer": "",
        "token_usage": None,
        "sources": [],
        "source_match": False,
        "page_match": False,
        "latency": {},
    }

    try:
        response = rag_service.answer_question(
            question=question_text,
            retrieval_mode="hybrid",
            top_k=4,
        )
    except Exception as e:
        base["execution_error"] = f"{type(e).__name__}: {e}"
        return base

    answer_data = response.get("answer", {})
    sources = response.get("sources", [])
    timing = response.get("metadata", {}).get("timing", {})
    pipeline_error = response.get("metadata", {}).get("error")

    base.update({
        "execution_success": pipeline_error is None and answer_data.get("status") != "error",
        "execution_error": pipeline_error,
        "answer_status": answer_data.get("status", "unknown"),
        "actual_answer": answer_data.get("answer", ""),
        "token_usage": answer_data.get("token_usage"),
        "sources": sources,
        "citation_validation": response.get("metadata", {}).get("validation", {}).get("citation_validation"),
        "answer_validation": {
            k: v for k, v in response.get("metadata", {}).get("validation", {}).get("answer_validation", {}).items()
            if k != "financial_claims"
        },
        "latency": timing,
        "total_latency": timing.get("total_latency", 0.0),
    })

    # Source and page match against retrieved evidence
    retrieved_sources = {s.get("source_filename", "") for s in sources}
    base["source_match"] = expected_source in retrieved_sources if expected_source else False
    actual_pages = set()
    for s in sources:
        if s.get("page_start") is not None:
            actual_pages.add(s["page_start"])
        if s.get("page_end") is not None:
            actual_pages.add(s["page_end"])
        for p in s.get("source_pages", []):
            if isinstance(p, int):
                actual_pages.add(p)
    base["page_match"] = bool(set(expected_pages) & actual_pages) if expected_pages else True

    # Correctness: only count if execution succeeded
    if not base["execution_success"]:
        base["answer_correct"] = False
        return base

    answer_lower = base["actual_answer"].lower()
    if not answerable:
        # Unanswerable question is correct only if the assistant abstained
        base["answer_correct"] = base["answer_status"] in (
            "insufficient_evidence", "out_of_scope", "needs_clarification"
        )
        base["correctness_method"] = "abstention_status"
    else:
        # Extract key numeric/token terms from expected summary for objective check
        import re
        expected_tokens = set(re.findall(r"[\d,]+(?:\.\d+)?%?|[a-z]{4,}", expected_summary.lower()))
        # Strip generic stop words
        stop = {"the", "minimum", "maximum", "amount", "fixed", "deposit", "annual",
                "charge", "charges", "interest", "rate", "rates", "per", "with", "from",
                "applicable", "online", "account", "card", "loan", "upi", "kyc", "is",
                "are", "for", "and", "that", "this", "under", "subject", "only"}
        key_tokens = [t for t in expected_tokens if t not in stop]
        if not key_tokens:
            key_tokens = [t for t in expected_tokens if not t.isdigit()]
        matched = [t for t in key_tokens if t in answer_lower]
        ratio = len(matched) / len(key_tokens) if key_tokens else 0.0
        base["keyword_match_ratio"] = ratio
        base["matched_key_terms"] = matched
        base["expected_key_terms"] = key_tokens
        base["answer_correct"] = ratio >= 0.6
        base["correctness_method"] = "key_terms_from_expected_answer_summary"
    return base


def main():
    parser = argparse.ArgumentParser(description="FinBase RAG Evaluation")
    parser.add_argument("--questions-path", type=str, default=str(DEFAULT_QUESTIONS_PATH))
    parser.add_argument("--output", type=str, default=str(DEFAULT_OUTPUT_PATH))
    parser.add_argument(
        "--delay", type=float, default=4.5,
        help="Seconds between live LLM requests to respect free-tier RPM limits (default: 4.5)",
    )
    args = parser.parse_args()

    print("=" * 70)
    print("FINBASE END-TO-END RAG EVALUATION")
    print("=" * 70)

    questions = load_questions(Path(args.questions_path))
    print(f"Loaded {len(questions)} questions from {args.questions_path}")

    print("\nInitializing services (existing vector store, no rebuild)...")
    components = build_rag_service(verbose=True)
    rag_service = components["rag_service"]
    if not components["llm_service"]:
        print("WARNING: LLM service unavailable; live answers cannot be generated.")

    results = []
    for i, q in enumerate(questions, 1):
        if i > 1 and args.delay > 0:
            time.sleep(args.delay)
        print(f"\n[{i}/{len(questions)}] {q.get('question_id', '')}: {q.get('question', '')[:65]}")
        r = evaluate_question(rag_service, q)
        results.append(r)
        print(f"  executed={r['execution_success']} status={r['answer_status']} "
              f"correct={r['answer_correct']} latency={r['latency'].get('total_latency', 0):.2f}s")
        if r["execution_error"]:
            print(f"  ERROR: {str(r['execution_error'])[:180]}")

    total = len(results)
    executed = [r for r in results if r["execution_success"]]
    failed = [r for r in results if not r["execution_success"]]
    answerable = [r for r in results if r["answerable"]]
    unanswerable = [r for r in results if not r["answerable"]]

    answerable_correct = sum(1 for r in answerable if r["answer_correct"])
    unanswerable_correct = sum(1 for r in unanswerable if r["answer_correct"])
    tokens = [r["token_usage"] for r in executed if r.get("token_usage")]
    total_input = sum(t.get("input_tokens") or 0 for t in tokens)
    total_output = sum(t.get("output_tokens") or 0 for t in tokens)

    final_results = {
        "evaluation_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "questions_path": str(args.questions_path),
        "model": components["llm_service"].model_name if components["llm_service"] else None,
        "total_questions": total,
        "successfully_executed": len(executed),
        "execution_failures": len(failed),
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "overall_metrics": {
            "execution_success_rate": len(executed) / total if total else 0.0,
            "answerable_correctness": answerable_correct / len(answerable) if answerable else 0.0,
            "answerable_correct_count": answerable_correct,
            "unanswerable_correctness": unanswerable_correct / len(unanswerable) if unanswerable else 0.0,
            "unanswerable_correct_count": unanswerable_correct,
            "source_match_rate": sum(1 for r in results if r["source_match"]) / total if total else 0.0,
            "page_match_rate": sum(1 for r in results if r["page_match"]) / total if total else 0.0,
            "avg_total_latency_seconds": sum(r["latency"].get("total_latency", 0) for r in results) / total if total else 0.0,
            "avg_llm_latency_seconds": sum(r["latency"].get("llm_latency", 0) for r in results) / total if total else 0.0,
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
        },
        "per_question_results": results,
    }

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=2, ensure_ascii=False)

    m = final_results["overall_metrics"]
    print("\n" + "=" * 70)
    print("EVALUATION SUMMARY")
    print("=" * 70)
    print(f"Total questions:          {total}")
    print(f"Successfully executed:    {len(executed)} / {total} ({m['execution_success_rate']:.1%})")
    print(f"Execution failures:       {len(failed)}")
    print(f"Answerable correctness:   {answerable_correct} / {len(answerable)} ({m['answerable_correctness']:.1%})")
    print(f"Unanswerable abstention:  {unanswerable_correct} / {len(unanswerable)} ({m['unanswerable_correctness']:.1%})")
    print(f"Source match rate:        {m['source_match_rate']:.1%}")
    print(f"Page match rate:          {m['page_match_rate']:.1%}")
    print(f"Avg total latency:        {m['avg_total_latency_seconds']:.2f}s")
    print(f"Avg LLM latency:          {m['avg_llm_latency_seconds']:.2f}s")
    print(f"Tokens (in/out):          {total_input} / {total_output}")
    print(f"Results saved to {args.output}")


if __name__ == "__main__":
    main()
