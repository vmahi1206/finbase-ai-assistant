"""Contextual, conservative detection/redaction of credentials and identifiers."""

import re
from typing import Dict, List


class SensitiveDataHandler:
    # Named credential contexts only; ordinary six-digit amounts are not OTPs.
    RULES = [
        ("otp", re.compile(r"\b(?:otp|one[- ]time password|verification code)\b\s*(?:is|:|=)?\s*(\d{4,8})\b", re.I)),
        ("upi_pin", re.compile(r"\bupi\s*pin\b\s*(?:is|:|=)?\s*(\d{4,6})\b", re.I)),
        ("atm_pin", re.compile(r"\b(?:atm|debit card)\s*pin\b\s*(?:is|:|=)?\s*(\d{4,6})\b", re.I)),
        ("password", re.compile(r"\bpassword\b\s*(?:is|:|=)\s*([^\s,;]+)", re.I)),
        ("api_key", re.compile(r"\b(?:api[_ -]?key|access[_ -]?token|auth[_ -]?token)\b\s*(?:is|:|=)\s*([A-Za-z0-9_\-./+=]{8,})", re.I)),
        ("aadhaar", re.compile(r"\baadhaar(?:\s+(?:number|no\.?))?\b\s*(?:is|:|=)?\s*(\d{4}[ -]?\d{4}[ -]?\d{4})\b", re.I)),
        ("pan", re.compile(r"\bpan(?:\s+(?:number|no\.?|card))?\b\s*(?:is|:|=)?\s*([A-Z]{5}\d{4}[A-Z])\b", re.I)),
        ("account_number", re.compile(r"\b(?:bank\s+)?account\s*(?:number|no\.?|#)\s*(?:is|:|=)?\s*(\d{9,18})\b", re.I)),
        ("payment_card", re.compile(r"\b(?:card|credit card|debit card)\s*(?:number|no\.?|#)\s*(?:is|:|=)?\s*((?:\d[ -]?){13,19})\b", re.I)),
    ]

    @staticmethod
    def _luhn_valid(value: str) -> bool:
        digits = [int(x) for x in re.sub(r"\D", "", value)]
        if not 13 <= len(digits) <= 19:
            return False
        checksum = 0
        parity = len(digits) % 2
        for index, digit in enumerate(digits):
            if index % 2 == parity:
                digit *= 2
                if digit > 9:
                    digit -= 9
            checksum += digit
        return checksum % 10 == 0

    def inspect_and_redact(self, text: str) -> Dict[str, object]:
        redacted = text
        detected: List[str] = []
        for label, pattern in self.RULES:
            if pattern.search(redacted):
                detected.append(label)
                redacted = pattern.sub(lambda m: m.group(0)[:m.start(1)-m.start(0)] + "[REDACTED]", redacted)
        # Unlabelled long card-like sequences are redacted only if they pass
        # Luhn, reducing false positives from legitimate policy numbers/amounts.
        card_pattern = re.compile(r"(?<!\d)(?:\d[ -]?){13,18}\d(?!\d)")
        if any(self._luhn_valid(m.group(0)) for m in card_pattern.finditer(redacted)):
            detected.append("payment_card_luhn")
            redacted = card_pattern.sub(
                lambda m: "[REDACTED_CARD]" if self._luhn_valid(m.group(0)) else m.group(0),
                redacted,
            )
        return {"contains_sensitive_data": bool(detected), "categories": detected, "redacted_text": redacted}

    @staticmethod
    def safe_notice() -> str:
        return "Please do not share passwords, PINs, OTPs, full card numbers or account credentials. I removed the sensitive value and cannot process credentials."
