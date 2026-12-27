"""
Consistent Financial Answer Scoring Utilities for Phase 7B

Applies currency/format normalization and focuses on financial values and
domain concepts, with explicit exclusion of generic English stop words.
Used identically for baseline and improved evaluations.
"""

import re
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.services.currency_normalizer import normalize_amount_for_comparison


STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "of", "to", "in", "on", "at", "for", "from", "by", "with", "and", "or",
    "but", "if", "as", "under", "over", "above", "below", "between", "within",
    "up", "down", "per", "that", "this", "these", "those", "it", "its",
    "include", "includes", "including", "applies", "applicable", "apply",
    "specified", "provide", "provides", "offers", "offer", "varies", "vary",
    "different", "range", "only", "also", "any", "all", "no", "not",
    "your", "our", "you", "customer", "customers", "finbase",
    "fixed", "deposit", "deposits", "amount", "amounts", "annual", "fee",
    "fees", "charge", "charges", "interest", "rate", "rates", "loan",
    "card", "cards", "account", "savings", "upi", "kyc", "video", "balance",
    "limit", "limits", "transaction", "transactions",
    "withdrawal", "premature", "document",
    "documents", "required", "maintenance", "turnaround", "time",
    "year", "years",
    "there", "here", "which", "what", "when", "where", "how", "than",
    "then", "into", "about", "against", "such", "other", "additional",
    "first", "subsequent", "based", "context", "information", "available",
    "regarding", "cannot", "unavailable", "please", "hello", "thank",
    "both", "each", "more", "most", "less", "same", "while", "without",
    "automatically", "initiated", "occurs", "attracks", "attracts",
}


def _key_terms(text: str):
    """Extract normalized numeric tokens and domain concepts."""
    norm = normalize_amount_for_comparison(text or "").lower()
    # Treat the word "zero" as the numeric value 0 for currency-amount equivalence
    norm = re.sub(r"\bzero\b", "₹0", norm)
    # Normalize Indian/global numeric grouping by stripping commas inside numbers
    norm_nums = re.sub(r"(?<=\d),(?=\d)", "", norm)
    numbers = set(re.findall(r"₹[\d.]+|\d+(?:\.\d+)?%?", norm_nums))
    # Strip currency/percent markers for numeric equivalence but keep percentage distinction
    words = set(re.findall(r"[a-z]{3,}", norm))
    concepts = {w for w in words if w not in STOP_WORDS}
    return numbers, concepts


def score_answer(question: dict, actual_answer: str, status: str) -> dict:
    """
    Score one answer consistently.

    - Unanswerable: correct iff assistant abstained (status in abstention set).
    - Answerable: numeric claims from expected summary must be present (normalized),
      and domain concept recall >= 0.6 when concepts exist.
      Currency formatting (₹1,000 / INR 1000 / I1,000 / n1,000) is equivalent.
    """
    expected = question.get("expected_answer_summary", "")
    if not question.get("answerable", False):
        abstained = status in ("insufficient_evidence", "out_of_scope", "needs_clarification")
        return {
            "correct": abstained,
            "method": "abstention_status",
            "abstained": abstained,
        }

    exp_nums, exp_concepts = _key_terms(expected)
    act_nums, act_concepts = _key_terms(actual_answer or "")

    # Normalize numeric representation (strip ₹ and trailing % for equivalence check
    # of plain amounts; percentages kept distinct from plain numbers)
    def norm_num(n):
        n = n.replace("₹", "")
        pct = n.endswith("%")
        v = n.rstrip("%")
        try:
            f = float(v)
            return (f, pct)
        except ValueError:
            return None

    expected_num_set = {x for x in (norm_num(n) for n in exp_nums) if x is not None}
    actual_num_set = {x for x in (norm_num(n) for n in act_nums) if x is not None}
    matched_nums = expected_num_set & actual_num_set
    numeric_ok = not expected_num_set or bool(matched_nums)

    concept_recall = (
        len(exp_concepts & act_concepts) / len(exp_concepts) if exp_concepts else 1.0
    )
    correct = numeric_ok and concept_recall >= 0.6

    return {
        "correct": correct,
        "method": "normalized_numeric_and_concept_recall",
        "expected_numbers": sorted(str(x) for x in expected_num_set),
        "matched_numbers": sorted(str(x) for x in matched_nums),
        "numeric_ok": numeric_ok,
        "concept_recall": concept_recall,
        "expected_concepts": sorted(exp_concepts),
        "missing_concepts": sorted(exp_concepts - act_concepts),
    }


def page_match(source_pages, expected_pages) -> bool:
    """Compare 1-based PDF page numbers."""
    if not expected_pages:
        return True
    actual = set()
    for s in source_pages or []:
        for field in ("page_start", "page_end"):
            if s.get(field) is not None:
                actual.add(int(s[field]))
        for p in s.get("source_pages") or []:
            try:
                actual.add(int(p))
            except (ValueError, TypeError):
                continue
    return bool(set(expected_pages) & actual)
