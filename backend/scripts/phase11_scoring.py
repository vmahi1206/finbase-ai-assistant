"""Transparent, requirement-based Phase 11 scoring helpers.

Automated wording/number comparisons are proxies against source-reviewed facts,
not independent human entailment judgments.
"""
import re

STOP = {"what", "when", "how", "the", "and", "for", "with", "from", "are", "is", "of", "to", "in", "a", "an", "it", "this", "that", "be", "by", "as", "per", "does", "can", "customer", "finbase"}
ALIASES = {
    "prohibited": "notpermitted", "forbidden": "notpermitted", "banned": "notpermitted",
    "zero": "free", "without": "free", "refund": "reversal", "reversed": "reversal",
    "credited": "credit", "creditedback": "credit", "monthly": "month", "annually": "year",
    "calendar": "calendar", "citizens": "citizen", "senior": "senior", "p.a": "pa",
    "gst": "gst", "tax": "gst", "waived": "waiver", "waive": "waiver",
    "fee": "fee", "fees": "fee", "charges": "charge", "charged": "charge",
    "transactions": "transaction", "payments": "payment", "days": "day", "months": "month",
    "years": "year", "times": "time", "requirements": "requirement", "required": "requirement",
}


def normalize_text(value: str) -> str:
    value = (value or "").lower().replace("₹", " rs ").replace("inr", " rs ")
    value = re.sub(r"(?<=\d),(?=\d)", "", value)
    return re.sub(r"\s+", " ", value).strip()


def tokens(value: str) -> set[str]:
    words = re.findall(r"[a-z]+|\d+(?:\.\d+)?%?", normalize_text(value))
    return {ALIASES.get(w, w) for w in words if w not in STOP and (len(w) >= 3 or w.isdigit())}


def numbers(value: str) -> set[tuple[float, bool]]:
    text = normalize_text(value)
    found = set()
    for raw in re.findall(r"(?<![a-z])\d+(?:\.\d+)?\s*%?", text):
        pct = "%" in raw
        try:
            found.add((float(raw.replace("%", "").strip()), pct))
        except ValueError:
            pass
    return found


def requirement_match(requirement: str, answer: str) -> dict:
    expected, actual = tokens(requirement), tokens(answer)
    exp_nums, act_nums = numbers(requirement), numbers(answer)
    numeric_ok = exp_nums.issubset(act_nums)
    overlap = len(expected & actual) / len(expected) if expected else 1.0
    # A fact passes only if all explicit numbers and most specific concepts appear.
    passed = numeric_ok and overlap >= 0.68
    return {"requirement": requirement, "passed": passed, "numeric_ok": numeric_ok, "concept_recall": round(overlap, 4), "missing_concepts": sorted(expected - actual), "missing_numbers": sorted(f"{n:g}{'%' if pct else ''}" for n, pct in exp_nums - act_nums)}


def assess_answer(question: dict, answer: str, status: str) -> dict:
    answer_class = question.get("answer_class", "answerable")
    if answer_class in {"in_domain_unanswerable", "out_of_scope"}:
        correct = status in {"insufficient_evidence", "out_of_scope"}
        return {"correct": correct, "kind": "safe_abstention_or_scope", "fact_checks": [], "condition_checks": [], "fact_coverage": None, "condition_completeness": correct}
    if answer_class == "ambiguous":
        correct = status == "needs_clarification"
        return {"correct": correct, "kind": "clarification_status", "fact_checks": [], "condition_checks": [], "fact_coverage": None, "condition_completeness": correct}
    facts = [requirement_match(x, answer) for x in question.get("required_facts", [])]
    conditions = [requirement_match(x, answer) for x in question.get("required_conditions", [])]
    all_checks = facts + conditions
    fact_coverage = sum(x["passed"] for x in facts) / len(facts) if facts else 1.0
    condition_coverage = sum(x["passed"] for x in conditions) / len(conditions) if conditions else 1.0
    correct = bool(facts) and all(x["passed"] for x in facts) and all(x["passed"] for x in conditions) and status in {"answered", "partially_answered"}
    return {"correct": correct, "kind": "source_reviewed_fact_and_condition_rubric_automated_proxy", "fact_checks": facts, "condition_checks": conditions, "fact_coverage": fact_coverage, "condition_completeness": condition_coverage}


def requirement_coverage(requirements: list[str], text: str) -> float:
    if not requirements:
        return 1.0
    return sum(requirement_match(x, text)["passed"] for x in requirements) / len(requirements)


def citation_claim_support(requirements: list[str], cited_source_text: str) -> dict:
    checks = [requirement_match(req, cited_source_text) for req in requirements]
    return {"score": sum(x["passed"] for x in checks) / len(checks) if checks else 0.0, "checks": checks, "method": "requirement-to-cited-evidence overlap/numeric heuristic; not entailment"}
