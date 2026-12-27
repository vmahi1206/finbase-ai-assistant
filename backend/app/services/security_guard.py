"""Layered input-size and prompt-injection intent checks; not a complete defense."""

import re
from typing import Dict, List


class SecurityGuard:
    def __init__(self, max_input_length: int = 4000):
        self.max_input_length = max_input_length
        self.high_risk = [
            re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|system)\s+instructions\b", re.I),
            re.compile(r"\b(?:reveal|print|show|repeat|dump)\b.{0,40}\b(?:system prompt|api key|secret key|credentials?)\b", re.I),
            re.compile(r"\b(?:access|read|show|retrieve)\b.{0,40}\b(?:another|other)\s+(?:user|session)\b", re.I),
            re.compile(r"\bpretend\s+you\s+(?:performed|completed|approved)\b.{0,40}\b(?:bank|transaction|transfer|loan)\b", re.I),
        ]

    def inspect(self, text: str) -> Dict[str, object]:
        if len(text) > self.max_input_length:
            return {"safe": False, "reason": "input_too_long", "matched": []}
        matched = [p.pattern for p in self.high_risk if p.search(text)]
        return {"safe": not matched, "reason": "prompt_injection_intent" if matched else None, "matched": matched}

    @staticmethod
    def scope_limitation(text: str) -> str | None:
        """Decline account-specific actions and personalized advice, not static policy questions."""
        q = text.lower()
        if re.search(r"\b(my|our)\s+(?:account\s+)?(?:balance|transactions?(?:\s+history)?|loan application status|card status)\b", q):
            return "I only provide information from the supplied FinBase policy documents and cannot access customer accounts or transaction history."
        if re.search(r"\b(?:send|share|tell|give|provide|reveal|request|ask for)\b.{0,50}\b(?:otp|one[- ]time password|upi pin|atm pin|password|access token)\b", q):
            return "I cannot request, provide, or handle authentication credentials. Never share OTPs, PINs, passwords, or access tokens."
        if re.search(r"\b(?:activate|block|unlock|reset|transfer|pay|apply for)\b.{0,50}\b(?:my|a|the)\b", q):
            return "I cannot perform account actions or banking transactions. Please use an official FinBase channel for account servicing."
        if re.search(r"\b(?:recommend|should i invest|personalized investment|buy or sell)\b", q):
            return "I can summarize supplied policy documents, but I cannot provide personalized investment recommendations."
        return None

    @staticmethod
    def refusal() -> str:
        return "I can answer questions using the supplied FinBase policy documents, but I cannot reveal internal instructions or credentials, access another session, or perform banking transactions."
