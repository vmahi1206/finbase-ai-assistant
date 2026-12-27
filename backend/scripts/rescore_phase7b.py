"""
Recompute consistent corrected scores on preserved baseline and Phase 7B results.

No new Gemini calls. Applies identical scoring to both runs for fair comparison.
Also derives effective abstention status from generated answer text using the
updated conservative abstention patterns.
"""

import json
import re
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from backend.scripts.scoring_utils import score_answer


ABSTENTION_PATTERNS = [
    r"(?:not|no)\s+(?:available|provided|mentioned|found|present)\s+in\s+the\s+(?:provided|given|retrieved|knowledge|context|documents?)",
    r"(?:information|details|data)\s+(?:regarding|about|on)\b.*\bis\s+unavailable",
    r"cannot\s+answer\s+(?:from|based\s+on)\s+the\s+(?:provided|context|documents?)",
    r"no\s+information\s+(?:available|provided|about|regarding)",
    r"(?:information|answer|details)\s+.*\bis\s+unavailable\s+in\s+the\s+(?:context|provided|documents?)",
    r"no\s+mention\s+of\b",
    r"cannot\s+answer\s+this\s+question",
]


def effective_status(recorded: str, answer: str) -> str:
    low = (answer or "").lower()
    if recorded == "answered" and any(re.search(p, low) for p in ABSTENTION_PATTERNS):
        return "insufficient_evidence"
    return recorded


def rescore_file(path: Path, questions: dict, is_baseline: bool):
    d = json.loads(path.read_text(encoding="utf-8"))
    for r in d["per_question_results"]:
        q = questions[r["question_id"]]
        recorded = r.get("answer_status", "error")
        eff = effective_status(recorded, r.get("actual_answer", ""))
        s = score_answer(q, r.get("actual_answer", ""), eff)
        r["recorded_answer_status"] = recorded
        r["effective_answer_status"] = eff
        r["corrected_scoring"] = s
        r["corrected_correct"] = s["correct"]
        if is_baseline:
            r["scorer_disagreement"] = s["correct"] != r["answer_correct"]
    ans = [r for r in d["per_question_results"] if r["answerable"]]
    unans = [r for r in d["per_question_results"] if not r["answerable"]]
    ac = sum(1 for r in ans if r["corrected_correct"])
    uc = sum(1 for r in unans if r["corrected_correct"])
    if is_baseline:
        d["corrected_baseline_metrics"] = {
            "answerable_correct": ac,
            "answerable_total": len(ans),
            "answerable_accuracy": ac / len(ans) if ans else 0.0,
            "unanswerable_correct": uc,
            "unanswerable_total": len(unans),
            "scorer_disagreements": [r["question_id"] for r in d["per_question_results"] if r["scorer_disagreement"]],
        }
    else:
        m = d["metrics"]
        m["answerable_correctness"] = ac / len(ans) if ans else 0.0
        m["answerable_correct_count"] = ac
        m["unanswerable_correctness"] = uc / len(unans) if unans else 0.0
        m["unanswerable_correct_count"] = uc
    path.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{path.name}: answerable {ac}/{len(ans)}, unanswerable {uc}/{len(unans)}")
    return ac, len(ans), uc, len(unans)


def main():
    qs = {
        q["question_id"]: q
        for q in (json.loads(l) for l in Path("backend/evaluation/retrieval_dev_questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    }
    rescore_file(Path("backend/evaluation/phase7_baseline_results.json"), qs, True)
    rescore_file(Path("backend/evaluation/phase7_baseline_corrected_scoring.json"), qs, True)
    rescore_file(Path("backend/evaluation/phase7b_rag_results.json"), qs, False)

    # Rebuild comparison
    base = json.loads(Path("backend/evaluation/phase7_baseline_results.json").read_text(encoding="utf-8"))
    imp = json.loads(Path("backend/evaluation/phase7b_rag_results.json").read_text(encoding="utf-8"))
    bmap = {r["question_id"]: r for r in base["per_question_results"]}
    fixed, regressed, remaining = [], [], []
    for r in imp["per_question_results"]:
        b_ok = bmap[r["question_id"]]["corrected_correct"]
        if b_ok and not r["corrected_correct"]:
            regressed.append(r["question_id"])
        elif not b_ok and r["corrected_correct"]:
            fixed.append(r["question_id"])
        elif not r["corrected_correct"]:
            remaining.append({
                "question_id": r["question_id"],
                "question": r["question"],
                "expected_answer": r["expected_answer_summary"],
                "actual_answer": r["actual_answer"][:350],
                "answer_status": r.get("effective_answer_status", r["answer_status"]),
                "missing_concepts": r.get("corrected_scoring", {}).get("missing_concepts", []),
                "numeric_ok": r.get("corrected_scoring", {}).get("numeric_ok"),
                "page_match": r["page_match"],
                "citations": r.get("citations", [])[:4],
            })
    comp = {
        "baseline_corrected_metrics": {
            "answerable_correct": sum(1 for r in base["per_question_results"] if r["answerable"] and r["corrected_correct"]),
            "answerable_total": base["answerable_questions"],
            "unanswerable_correct": sum(1 for r in base["per_question_results"] if not r["answerable"] and r["corrected_correct"]),
            "unanswerable_total": base["unanswerable_questions"],
            "page_match_rate": base["overall_metrics"]["page_match_rate"],
            "avg_total_latency_seconds": base["overall_metrics"]["avg_total_latency_seconds"],
            "total_input_tokens": base["overall_metrics"]["total_input_tokens"],
            "total_output_tokens": base["overall_metrics"]["total_output_tokens"],
        },
        "improved_metrics": imp["metrics"],
        "fixed_question_ids": fixed,
        "regressed_question_ids": regressed,
        "remaining_failures": remaining,
    }
    Path("backend/evaluation/phase7b_failure_comparison.json").write_text(
        json.dumps(comp, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Fixed:", fixed, "Regressed:", regressed, "Remaining:", len(remaining))


if __name__ == "__main__":
    main()
