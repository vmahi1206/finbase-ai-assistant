"""Clarification state helpers for genuinely underspecified financial questions."""

import re
from typing import Any, Dict, Optional


class ClarificationService:
    def __init__(self, query_analyzer):
        self.query_analyzer = query_analyzer

    def identify_missing(self, question: str, analysis: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        q = question.lower()
        variants = analysis.get("variants") or []
        products = analysis.get("products") or []
        has_variant = bool(variants) or any(v in q for v in ("neo", "luxe", "metal"))
        # A broad plural/comparison request is safely answerable as a supported comparison.
        broad_comparison = bool(re.search(r"\b(?:fees|variants|compare|all cards|each card)\b", q))
        if re.search(r"\b(?:annual|joining)\s+(?:credit\s+card\s+)?fee\b|\bcredit card fee\b", q) and not has_variant and not broad_comparison:
            return {
                "kind": "credit_card_variant",
                "original_question": question,
                "clarification_question": "Which credit card variant do you mean: Neo, Luxe or Metal?",
                "allowed_values": ["Neo", "Luxe", "Metal"],
            }
        return None

    def begin(self, session, pending: Dict[str, Any]) -> None:
        session.pending_clarification = pending

    def clear(self, session) -> None:
        session.pending_clarification = None
