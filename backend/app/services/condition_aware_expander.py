"""Small, generic condition companion selection over existing chunk metadata.

No answers or product-specific values are embedded here. Supplements must come
from the same source document and share query terms plus a policy-condition cue.
"""
import re
from typing import Any


STOP = {
    "what", "when", "where", "how", "does", "are", "the", "for", "with", "from",
    "and", "can", "my", "is", "a", "an", "of", "to", "in", "on", "do", "i", "if",
}
TERM_ALIASES = {"fees": "fee", "charges": "charge", "rates": "rate", "limits": "limit", "requirements": "requirement", "payments": "payment", "transactions": "transaction", "failed": "fail", "fails": "fail", "reversed": "reverse", "reversal": "reverse", "refunds": "refund", "withdrawals": "withdrawal"}
CONDITION_CUES = re.compile(
    r"\b(?:not permitted|not allowed|prohibited|only after|minimum|maximum|at least|"
    r"within|before|after|subject to|waived|waiver|exceeds|if|unless|plus\s+(?:\d+(?:\.\d+)?%\s*)?gst|"
    r"tax applicability|non-refundable|eligible)\b", re.I
)
HARD_RESTRICTION = re.compile(r"\b(?:not permitted|not allowed|prohibited|strictly forbidden)\b", re.I)
PRODUCT_SCOPES = ("neo", "luxe", "metal", "video kyc")
INTENT_TERMS = {"fee", "fees", "charge", "charges", "rate", "rates", "limit", "limits", "eligible", "eligibility", "requirement", "requirements", "foreclosure", "withdrawal", "cashback", "reward", "transfer", "reversal", "refund", "failed", "fail", "dispute", "dormant", "inactive", "security", "document", "repayment", "tenure", "interest", "payment", "minimum", "maximum"}
MATERIAL_ANCHORS = ("foreclosure", "prepayment", "cashback", "withdrawal", "dispute", "refund", "reversal", "fail", "waiver", "exclusion", "interest", "rate", "fee", "charge", "limit", "eligibility", "requirement", "dormant", "inactive", "security", "document", "repayment", "tenure", "minimum", "maximum")


def _text(chunk: dict[str, Any]) -> str:
    return str(chunk.get("text") or chunk.get("original_text") or chunk.get("embedding_text") or "")


class ConditionAwareEvidenceExpander:
    def __init__(self, max_companions: int = 4, max_companion_words: int = 230):
        self.max_companions = max(0, max_companions)
        self.max_companion_words = max(60, max_companion_words)

    def select(self, question: str, primary: list[dict[str, Any]], all_chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not primary or not all_chunks or not self.max_companions:
            return []
        q_terms = {TERM_ALIASES.get(w, w) for w in re.findall(r"[a-z0-9]+", question.lower()) if len(w) > 2 and w not in STOP}
        existing_ids = {c.get("chunk_id") for c in primary}
        source_names = {c.get("source_filename") for c in primary if c.get("source_filename")}
        categories = {c.get("category") for c in primary if c.get("category")}
        required_scopes = [phrase for phrase in PRODUCT_SCOPES if phrase in question.lower()]
        primary_text = " ".join(_text(c).lower() for c in primary)
        candidates = []
        seen_text = set()
        for chunk in all_chunks:
            cid = chunk.get("chunk_id")
            text = _text(chunk)
            low = text.lower()
            if not cid or cid in existing_ids or not text or chunk.get("source_filename") not in source_names:
                continue
            if categories and chunk.get("category") and chunk.get("category") not in categories:
                continue
            if required_scopes and not any(scope in low for scope in required_scopes):
                continue
            candidate_terms = {TERM_ALIASES.get(w, w) for w in re.findall(r"[a-z0-9]+", low)}
            overlap = q_terms.intersection(candidate_terms)
            material_query_terms = q_terms.intersection(INTENT_TERMS)
            segments = re.split(r"(?<=[.!?])\s+|[•▪]", text)
            matching_segments = []
            for segment in segments:
                seg_terms = {TERM_ALIASES.get(w, w) for w in re.findall(r"[a-z0-9]+", segment.lower())}
                seg_cues = CONDITION_CUES.findall(segment)
                if seg_cues and material_query_terms.intersection(seg_terms):
                    matching_segments.append((segment, seg_cues))
            if not overlap or not matching_segments:
                continue
            anchor = next((term for term in MATERIAL_ANCHORS if TERM_ALIASES.get(term, term) in q_terms), None)
            if anchor and TERM_ALIASES.get(anchor, anchor) not in candidate_terms:
                continue
            # Don't add a duplicate/condition already contained in selected text.
            if HARD_RESTRICTION.search(text) and HARD_RESTRICTION.search(primary_text):
                continue
            normalized = re.sub(r"^q\d+\s*:", "", low.strip())
            normalized = re.sub(r"\(operational (?:case|inquiry)\s*\d+\)", "", normalized)
            normalized = re.sub(r"\[reference[^\]]*\]", "", normalized)
            normalized = re.sub(r"(?:applicability|tier scope|verification note|exception criteria|escalation sla|billing engine code|verification reference|switch route|security event log):[^\n]*", "", normalized)
            normalized = re.sub(r"\W+", " ", normalized).strip()
            if normalized in seen_text:
                continue
            words = set(re.findall(r"[a-z0-9]+", low))
            if any(words and len(words & set(re.findall(r"[a-z0-9]+", _text(p).lower()))) / max(1, len(words | set(re.findall(r"[a-z0-9]+", _text(p).lower())))) >= 0.72 for p in primary):
                continue
            seen_text.add(normalized)
            parent_match = any(
                chunk.get("parent_block_id") and chunk.get("parent_block_id") == p.get("parent_block_id")
                for p in primary
            )
            verified = chunk.get("page_verified") is True
            matching_text = " ".join(segment for segment, _ in matching_segments)
            cues = [cue for _, group in matching_segments for cue in group]
            hard_restriction = bool(HARD_RESTRICTION.search(matching_text))
            asks_for_amount_or_rate = bool(q_terms.intersection({"fee", "charge", "cost", "rate", "limit", "amount", "price"}))
            carries_financial_value = bool(re.search(r"(?:\d+(?:\.\d+)?\s*%|[₹]|\b(?:rs\.?|inr)\s*\d|\bI\s*\d)", text, re.I))
            if asks_for_amount_or_rate and not hard_restriction and not carries_financial_value:
                continue
            score = len(overlap) * 1.0 + min(len(cues), 3) * 0.35 + (0.5 if parent_match else 0) + (0.05 if verified else 0) + (10 if hard_restriction else 0)
            candidate = dict(chunk)
            candidate["text"] = text
            candidate["condition_companion"] = True
            candidate["condition_cues"] = sorted(set(c.lower() for c in cues))
            candidate["condition_match_terms"] = sorted(overlap)
            candidate["contains_hard_restriction"] = hard_restriction
            candidate["condition_selection_score"] = score
            candidates.append(candidate)
        candidates.sort(key=lambda c: c["condition_selection_score"], reverse=True)
        return candidates[: self.max_companions]
