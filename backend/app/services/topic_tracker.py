"""Topic transition helpers built on the existing financial query analyzer."""

from typing import Any, Dict, Optional
import re


class TopicTracker:
    def __init__(self, query_analyzer):
        self.query_analyzer = query_analyzer

    def analyze(self, question: str, session) -> Dict[str, Any]:
        analysis = self.query_analyzer.analyze(question)
        categories = analysis.get("categories") or []
        products = analysis.get("products") or []
        variants = analysis.get("variants") or []
        new_category = categories[0] if len(categories) == 1 else None
        explicit_change = bool(new_category and session.active_category and new_category != session.active_category)
        ambiguous = len(categories) > 1
        intent = analysis.get("intent") or self._infer_intent(question)
        return {
            "analysis": analysis,
            "category": new_category or (session.active_category if not explicit_change else None),
            "product": (variants[0] if variants else (products[0] if products else None)),
            "intent": intent,
            "topic_changed": explicit_change,
            "ambiguous": ambiguous,
        }

    def update(self, session, result: Dict[str, Any]) -> None:
        if result.get("topic_changed"):
            session.pending_clarification = None
        if result.get("category"):
            session.active_category = result["category"]
        if result.get("product"):
            session.active_product = result["product"]
        if result.get("intent"):
            session.active_intent = result["intent"]

    @staticmethod
    def _infer_intent(question: str) -> Optional[str]:
        """Small generic intent labels; category/product detection remains in the existing analyzer."""
        q = question.lower()
        if re.search(r"\b(?:annual|joining|processing|membership) fee\b|\bcharges?\b", q):
            return "fees_and_charges"
        if re.search(r"\b(?:interest|cashback|yield)\s+rate\b|\brate slabs?\b", q):
            return "rates_and_rewards"
        if re.search(r"\b(?:limit|maximum|minimum amount|balance requirement)\b", q):
            return "limits_and_thresholds"
        if re.search(r"\b(?:documents?|eligibility|requirements?)\b", q):
            return "eligibility_or_documents"
        if re.search(r"\b(?:refund|reversal|failed payment|dispute)\b", q):
            return "payment_resolution"
        if re.search(r"\b(?:security|fraud|kyc|verification)\b", q):
            return "security_and_verification"
        return None

    @staticmethod
    def reset(session) -> None:
        session.active_category = None
        session.active_product = None
        session.active_intent = None
        session.pending_clarification = None
