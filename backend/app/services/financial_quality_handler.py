"""
Financial Data Quality Handler for FinBase Financial RAG System

Handles financial data quality flags and distinguishes between:

- Valid Indian number formatting (1,00,000) - NOT corrupted
- Harmless formatting issues
- Corrupted currency glyphs (square character instead of ₹)
- Malformed financial values
- Unresolved table relationships
- Genuinely ambiguous numerical evidence

Does not automatically penalize every flagged chunk. When a chunk contains
an ambiguous financial amount, preserves the text and source reference but
marks the affected evidence as unreliable.
"""

import re
from typing import Any, Dict, List, Optional, Tuple


class FinancialQualityHandler:
    """
    Handles financial data quality assessment and flagging.

    Distinguishes between:
    - Valid Indian number formatting (1,00,000) - valid, not corrupted
    - Corrupted currency glyphs (square character instead of ₹)
    - Malformed financial values
    - Unresolved table relationships
    - Genuinely ambiguous numerical evidence
    """

    def __init__(self):
        # Patterns for financial values
        self.currency_patterns = [
            r"₹\s?[\d,]+(?:\.\d+)?",  # ₹1,000, ₹1,00,000
            r"\$\s?[\d,]+(?:\.\d+)?",  # $5,000
            r"€\s?[\d,]+(?:\.\d+)?",  # €1,000
            r"[\d,]+(?:\.\d+)?\s*(?:lakh|lakh|LAKH)",  # Indian format words
        ]

        # Percentage patterns
        self.percentage_patterns = [
            r"\d+\.\d+%",  # 3.50%
            r"\d+%",  # 3%
        ]

        # Corrupted currency: square character instead of ₹
        self.corrupted_currency_patterns = [
            r"[\u25a0-\u25ff]",  # Geometric shapes (square, etc.)
            r"□",  # Square character
            r"▯",  # White square
        ]

        # Malformed financial values
        self.malformed_patterns = [
            r"\d+,\d{1},\d{3}",  # Wrong Indian format: 1,0,000
            r"\d{4,},\d{3}",  # Too many digits before comma
        ]

    def analyze_quality(
        self,
        text: str,
        existing_flags: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Analyze financial text for quality issues.

        Args:
            text: Text to analyze.
            existing_flags: Existing quality flags from preprocessing.

        Returns:
            Dictionary with quality assessment:
            - has_quality_issues: Boolean
            - quality_flags: List of flag dictionaries
            - unreliable_financial_content: Boolean
            - currency_amounts: List of detected currency amounts
            - percentages: List of detected percentages
            - corrupted_currency: Boolean
            - malformed_values: List of malformed values
        """
        if existing_flags is None:
            existing_flags = []

        quality_flags = list(existing_flags)  # Copy existing flags

        # Detect currency amounts
        currency_amounts = []
        for pattern in self.currency_patterns:
            matches = re.findall(pattern, text)
            currency_amounts.extend(matches)

        # Detect percentages
        percentages = []
        for pattern in self.percentage_patterns:
            matches = re.findall(pattern, text)
            percentages.extend(matches)

        # Detect corrupted currency symbols
        corrupted_currency = False
        corrupted_chars = []
        for pattern in self.corrupted_currency_patterns:
            matches = re.findall(pattern, text)
            if matches:
                corrupted_currency = True
                corrupted_chars.extend(matches)

        # Detect malformed financial values
        malformed_values = []
        for pattern in self.malformed_patterns:
            matches = re.findall(pattern, text)
            malformed_values.extend(matches)

        # Determine if there are unreliable financial values
        unreliable = False
        if corrupted_currency:
            unreliable = True
        if malformed_values:
            unreliable = True

        # Build quality flags list
        quality_flags_list = list(existing_flags)  # Start with existing

        if corrupted_currency:
            quality_flags.append({
                "type": "corrupted_currency_symbol",
                "issue": "Rupee symbol may be rendered as square character",
                "candidates": corrupted_chars,
                "severity": "medium",
            })

        if malformed_values:
            quality_flags.append({
                "type": "malformed_financial_value",
                "issue": "Financial value may be malformed",
                "values": malformed_values,
                "severity": "high",
            })

        # Determine overall quality status
        has_quality_issues = len(quality_flags) > len(existing_flags)

        return {
            "has_quality_issues": has_quality_issues,
            "quality_flags": quality_flags,
            "unreliable_financial_content": unreliable,
            "currency_amounts": currency_amounts,
            "percentages": percentages,
            "corrupted_currency": corrupted_currency,
            "malformed_values": malformed_values,
            "existing_flags_preserved": len(existing_flags),
        }

    def is_financially_reliable(
        self,
        quality_flags: List[Dict[str, Any]],
    ) -> bool:
        """
        Determine if financial content is reliable based on quality flags.

        Args:
            quality_flags: List of quality flag dictionaries.

        Returns:
            True if financial content is reliable, False if unreliable.
        """
        for flag in quality_flags:
            flag_type = flag.get("type", "")
            severity = flag.get("severity", "low")

            # Corrupted currency and malformed values make content unreliable
            if flag_type in ("corrupted_currency_symbol", "malformed_financial_value"):
                if severity in ("high", "medium"):
                    return False

        return True

    def get_reliability_score(
        self,
        quality_flags: List[Dict[str, Any]],
    ) -> float:
        """
        Calculate a reliability score (0.0 to 1.0) based on quality flags.

        Args:
            quality_flags: List of quality flag dictionaries.

        Returns:
            Reliability score between 0.0 and 1.0.
        """
        if not quality_flags:
            return 1.0

        score = 1.0
        for flag in quality_flags:
            flag_type = flag.get("type", "")
            severity = flag.get("severity", "low")

            if flag_type == "corrupted_currency_symbol":
                score -= 0.3 if severity == "high" else 0.2
            elif flag_type == "malformed_financial_value":
                score -= 0.4 if severity == "high" else 0.2
            elif flag_type == "isolated_percentage":
                score -= 0.1
            elif flag_type == "comma_separated_large_number":
                score -= 0.05

        return max(score, 0.0)


if __name__ == "__main__":
    # Quick test
    handler = FinancialQualityHandler()

    test_texts = [
        "The synthetic example amount is ₹42.",  # Synthetic, valid currency format
        "The synthetic example fee is 4% plus a generic tax label.",  # Synthetic, valid percentage format
        "The amount is □42.",  # Synthetic corrupted-currency example
        "The synthetic amount is 1,0,42.",  # Synthetic malformed value
        "The synthetic rate is 3.25% p.a.",  # Synthetic valid percentage
    ]

    for text in test_texts:
        result = handler.analyze_quality(text)
        print(f"\nText: {text}")
        print(f"  Reliable: {handler.is_financially_reliable(result['quality_flags'])}")
        print(f"  Reliability score: {handler.get_reliability_score(result['quality_flags']):.2f}")
        print(f"  Currency amounts: {result['currency_amounts']}")
        print(f"  Corrupted currency: {result['corrupted_currency']}")
        print(f"  Malformed values: {result['malformed_values']}")
