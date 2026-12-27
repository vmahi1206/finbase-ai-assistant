"""
Phase 7B End-to-End RAG Evaluation (live Gemini, selected retrieval config E1)

Writes:
- backend/evaluation/phase7b_rag_results.json
- backend/evaluation/phase7b_failure_comparison.json

Usage:
    python -m backend.scripts.evaluate_phase7b_rag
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
from backend.scripts.scoring_utils import score_answer, page_match


QUESTIONS = Path("backend/evaluation/retrieval_dev_questions.jsonl")
BASELINE = Path("backend/evaluation/phase7_baseline_results.json")
OUTPUT = Path("backend/evaluation/phase7b_rag_results.json")
COMPARISON = Path("backend/evaluation/phase7b_failure_comparison.json")

# Selected configuration from retrieval-only experiments (E1_budget1500)
SELECTED = {
    "candidate_top_k": 30,
    "rerank": True,
    "template_dedup": True,
    "intent_matching": True,
    "policy_section_bonus": 0.15,
    "verified_pages": True,
    "currency_normalization": True,
    "max_context_chunks": 5,
    "max_context_tokens": 1500,
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=4.5)
    args = parser.parse_args()

    questions = [json.loads(l) for l in QUESTIONS.read_text(encoding="utf-8").splitlines() if l.strip()]
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    baseline_by_id = {r["question_id"]: r for r in baseline["per_question_results"]}

    print("Building shared components (embedding + reranker + Gemini, single instance each)...")
    comp = build_rag_service(
        with_llm=True,
        with_reranker=True,
        max_context_chunks=SELECTED["max_context_chunks"],
        max_context_tokens=SELECTED["max_context_tokens"],
        policy_section_bonus=SELECTED["policy_section_bonus"],
        verbose=True,
    )
    if not comp["llm_service"]:
        print("FATAL: LLM service unavailable")
        sys.exit(1)
    rag = comp["rag_service"]

    results = []
    for i, q in enumerate(questions, 1):
        if i > 1 and args.delay > 0:
            time.sleep(args.delay)
        print(f"\n[{i}/{len(questions)}] {q['question_id']}: {q['question'][:60]}")
        try:
            response = rag.answer_question(
                question=q["question"],
                retrieval_mode="hybrid",
                top_k=4,
                candidate_top_k=SELECTED["candidate_top_k"],
                enable_reranking=SELECTED["rerank"],
                enable_verified_pages=SELECTED["verified_pages"],
                enable_currency_normalization=SELECTED["currency_normalization"],
                policy_section_bonus=SELECTED["policy_section_bonus"],
            )
        except Exception as e:
            results.append({
                "question_id": q["question_id"],
                "question": q["question"],
                "answerable": q["answerable"],
                "execution_success": False,
                "execution_error": f"{type(e).__name__}: {e}",
                "answer_status": "error",
                "actual_answer": "",
                "corrected_correct": False,
            })
            print(f"  ERROR: {e}")
            continue

        ans = response["answer"]
        sources = response["sources"]
        timing = response["metadata"]["timing"]
        val = response["metadata"]["validation"]
        score = score_answer(q, ans.get("answer", ""), ans.get("status", ""))
        citations = ans.get("citations", [])

        citation_valid = not val["citation_validation"].get("invalid_citations")
        unvalidated = val["answer_validation"].get("unvalidated_claims", [])
        supported_claims = val["answer_validation"].get("validated_count", 0)
        total_claims = val["answer_validation"].get("total_claims", 0)
        claim_support = supported_claims / total_claims if total_claims else (1.0 if score["correct"] else 0.0)

        entry = {
            "question_id": q["question_id"],
            "question": q["question"],
            "category": q["category"],
            "answerable": q["answerable"],
            "expected_answer_summary": q["expected_answer_summary"],
            "expected_source": q["expected_source_filename"],
            "expected_pages": q["expected_source_pages"],
            "execution_success": response["metadata"].get("error") is None and ans.get("status") != "error",
            "execution_error": response["metadata"].get("error"),
            "answer_status": ans.get("status"),
            "actual_answer": ans.get("answer", ""),
            "corrected_correct": score["correct"],
            "corrected_scoring": score,
            "source_match": q["expected_source_filename"] in {s["source_filename"] for s in sources},
            "page_match": page_match(sources, q["expected_source_pages"]),
            "citation_valid": citation_valid,
            "citation_count": len(citations),
            "citation_claim_support": claim_support,
            "citations": [
                {
                    "source_id": c["source_id"],
                    "source_filename": c["source_filename"],
                    "source_pages": c["source_pages"],
                    "section_number": c["section_number"],
                    "section_title": c["section_title"],
                }
                for c in citations
            ],
            "token_usage": ans.get("token_usage"),
            "latency": timing,
            "retrieval_config": response["metadata"]["config"],
        }
        results.append(entry)
        print(f"  executed={entry['execution_success']} status={entry['answer_status']} "
              f"correct={entry['corrected_correct']} pages={entry['page_match']} "
              f"lat={timing.get('total_latency', 0):.2f}s")

    n = len(results)
    executed = [r for r in results if r["execution_success"]]
    ans = [r for r in results if r["answerable"]]
    unans = [r for r in results if not r["answerable"]]
    ans_correct = sum(1 for r in ans if r["corrected_correct"])
    unans_correct = sum(1 for r in unans if r["corrected_correct"])
    tokens = [r["token_usage"] for r in executed if r.get("token_usage")]
    in_tok = sum(t.get("input_tokens") or 0 for t in tokens)
    out_tok = sum(t.get("output_tokens") or 0 for t in tokens)
    avg_support = sum(r.get("citation_claim_support", 0) for r in executed) / len(executed) if executed else 0.0

    summary = {
        "evaluation_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model": comp["llm_service"].model_name,
        "selected_retrieval_config": SELECTED,
        "total_questions": n,
        "successfully_executed": len(executed),
        "execution_failures": n - len(executed),
        "metrics": {
            "execution_success_rate": len(executed) / n if n else 0.0,
            "answerable_correctness": ans_correct / len(ans) if ans else 0.0,
            "answerable_correct_count": ans_correct,
            "answerable_total": len(ans),
            "unanswerable_correctness": unans_correct / len(unans) if unans else 0.0,
            "unanswerable_correct_count": unans_correct,
            "unanswerable_total": len(unans),
            "source_match_rate": sum(1 for r in results if r["source_match"]) / n if n else 0.0,
            "page_match_rate": sum(1 for r in results if r["page_match"]) / n if n else 0.0,
            "citation_identifier_validity": sum(1 for r in executed if r["citation_valid"]) / len(executed) if executed else 0.0,
            "citation_claim_support_avg": avg_support,
            "avg_retrieval_latency_seconds": sum(r["latency"].get("retrieval_latency", 0) + r["latency"].get("reranking_latency", 0) for r in results) / n if n else 0.0,
            "avg_llm_latency_seconds": sum(r["latency"].get("llm_latency", 0) for r in results) / n if n else 0.0,
            "avg_total_latency_seconds": sum(r["latency"].get("total_latency", 0) for r in results) / n if n else 0.0,
            "total_input_tokens": in_tok,
            "total_output_tokens": out_tok,
        },
        "per_question_results": results,
    }
    OUTPUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Failure comparison vs baseline (using consistent corrected scoring)
    fixed = []
    regressed = []
    remaining = []
    for r in results:
        b = baseline_by_id.get(r["question_id"], {})
        b_correct = b.get("corrected_correct", b.get("answer_correct", False))
        if b_correct and not r["corrected_correct"]:
            regressed.append(r["question_id"])
        elif not b_correct and r["corrected_correct"]:
            fixed.append(r["question_id"])
        elif not r["corrected_correct"]:
            remaining.append({
                "question_id": r["question_id"],
                "question": r["question"],
                "expected_answer": r["expected_answer_summary"],
                "actual_answer": r["actual_answer"][:350],
                "answer_status": r["answer_status"],
                "missing_concepts": r.get("corrected_scoring", {}).get("missing_concepts", []),
                "numeric_ok": r.get("corrected_scoring", {}).get("numeric_ok"),
                "page_match": r["page_match"],
                "citations": r.get("citations", [])[:4],
            })
    comparison = {
        "baseline_corrected_metrics": {
            "answerable_correct": sum(1 for r in baseline["per_question_results"] if r.get("corrected_correct")),
            "answerable_total": baseline["answerable_questions"],
            "unanswerable_correct": sum(1 for r in baseline["per_question_results"] if not r["answerable"] and r.get("corrected_correct")),
            "unanswerable_total": baseline["unanswerable_questions"],
            "page_match_rate": baseline["overall_metrics"]["page_match_rate"],
            "avg_total_latency_seconds": baseline["overall_metrics"]["avg_total_latency_seconds"],
            "total_input_tokens": baseline["overall_metrics"]["total_input_tokens"],
            "total_output_tokens": baseline["overall_metrics"]["total_output_tokens"],
        },
        "improved_metrics": summary["metrics"],
        "fixed_question_ids": fixed,
        "regressed_question_ids": regressed,
        "remaining_failures": remaining,
    }
    COMPARISON.write_text(json.dumps(comparison, indent=2, ensure_ascii=False), encoding="utf-8")

    m = summary["metrics"]
    print("\n" + "=" * 70)
    print("PHASE 7B END-TO-END SUMMARY")
    print("=" * 70)
    print(f"Executed:            {len(executed)}/{n} ({m['execution_success_rate']:.1%})")
    print(f"Answerable correct:  {ans_correct}/{len(ans)} ({m['answerable_correctness']:.1%})")
    print(f"Unanswerable abstain:{unans_correct}/{len(unans)} ({m['unanswerable_correctness']:.1%})")
    print(f"Source / Page match: {m['source_match_rate']:.1%} / {m['page_match_rate']:.1%}")
    print(f"Citation ID validity:{m['citation_identifier_validity']:.1%} | claim support {m['citation_claim_support_avg']:.1%}")
    print(f"Avg latency: total={m['avg_total_latency_seconds']:.2f}s retrieval={m['avg_retrieval_latency_seconds']:.2f}s llm={m['avg_llm_latency_seconds']:.2f}s")
    print(f"Tokens (in/out):     {in_tok} / {out_tok}")
    print(f"Fixed: {len(fixed)} | Regressed: {len(regressed)} | Remaining failures: {len(remaining)}")
    print(f"Saved to {OUTPUT}")


if __name__ == "__main__":
    main()
