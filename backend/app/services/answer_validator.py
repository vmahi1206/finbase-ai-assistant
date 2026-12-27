"""
Answer Validator for FinBase Financial RAG System

Validates financial answers for numerical accuracy, condition preservation,
and consistency with retrieved context. Does NOT guarantee correctness -
provides heuristic validation only.

Validates:
- Financial amounts (₹ amounts, percentages)
- Interest rates
- Transaction limits
- Fees and GST
- Dates and time periods
- Product variants
- Eligibility conditions

Does NOT:
- Guarantee answer correctness
- Guarantee no hallucination
- Guess missing digits
- Auto-correct ambiguous values
"""

import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add project root to path for imports
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))


logger = logging.getLogger(__name__)


class FinancialAnswerValidator:
    """
    Validates financial answers against retrieved evidence.

    Checks financial values, percentages, conditions, and product-specific
    information against retrieved context. Does not guarantee correctness
    but flags potential issues for manual review.
    """

    def __init__(self):
        # Financial value pattern (₹ amounts, percentages, plain numbers)
        self.financial_value_pattern = re.compile(
            r"(?:₹|Rs?\.?|Rs)?\s?[\d,]+(?:\.\d+)?%?",
            re.IGNORECASE,
        )
        # Percentage pattern
        self.percentage_pattern = re.compile(r"\d+\.?\d*%")
        # Currency amount pattern
        self.currency_pattern = re.compile(
            r"₹\s?[\d,]+(?:\.\d+)?",
        )

    def validate_answer(
        self,
        question: str,
        answer: str,
        retrieved_context: str,
        citations: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Validate an answer against retrieved context.

        Args:
            question: Customer question.
            answer: LLM-generated answer.
            retrieved_context: Retrieved context text.
            citations: List of citation dictionaries.

        Returns:
            Dictionary with validation results including:
            - is_valid: Boolean indicating answer appears valid
            - validation_issues: List of validation issues
            - financial_claims: List of financial claims found
            - validated_claims: List of claims supported by context
            - unvalidated_claims: List of claims not supported by context
            - confidence_score: Confidence score (0.0 to 1.0)
        """
        validation_issues = []
        financial_claims = []
        validated_claims = []
        unvalidated_claims = []

        # Extract financial claims from answer
        answer_claims = self._extract_financial_claims(answer)
        financial_claims = answer_claims

        # Extract context text for comparison
        context_text = retrieved_context.lower() if retrieved_context else ""

        # Validate each claim
        for claim in answer_claims:
            claim_text = claim.get("text", "")
            claim_type = claim.get("type", "unknown")

            # Check if claim is supported by context
            is_supported = self._is_claim_supported(claim_text, context_text)

            claim_result = {
                "claim": claim_text,
                "type": claim_type,
                "supported": is_supported,
            }

            if is_supported:
                validated_claims.append(claim_result)
            else:
                unvalidated_claims.append(claim_result)
                validation_issues.append({
                    "type": "unsupported_claim",
                    "claim": claim_text,
                    "reason": "Claim not supported by retrieved context",
                })

        # Check for missing conditions
        missing_conditions = self._check_missing_conditions(
            question, answer, retrieved_context
        )
        if missing_conditions:
            validation_issues.extend(missing_conditions)

        # Calculate confidence score
        total_claims = len(financial_claims)
        validated_count = len(validated_claims)
        confidence_score = validated_count / total_claims if total_claims > 0 else 1.0

        is_valid = len(validation_issues) == 0

        return {
            "is_valid": is_valid,
            "validation_issues": validation_issues,
            "missing_conditions": missing_conditions,
            "condition_coverage": 1.0 if not missing_conditions else 0.0,
            "financial_claims": financial_claims,
            "validated_claims": validated_claims,
            "unvalidated_claims": unvalidated_claims,
            "confidence_score": confidence_score,
            "total_claims": total_claims,
            "validated_count": validated_count,
        }

    def _extract_financial_claims(self, text: str) -> List[Dict[str, Any]]:
        """Extract financial claims from text."""
        claims = []

        # Find currency amounts
        for match in re.finditer(self.currency_pattern, text):
            claim_text = match.group()
            claims.append({
                "text": claim_text,
                "type": "currency_amount",
                "start": match.start(),
                "end": match.end(),
            })

        # Find percentages
        for match in re.finditer(self.percentage_pattern, text):
            claim_text = match.group()
            # Avoid double-counting if already captured as currency
            if not any(
                c["start"] <= match.start() < c["end"] for c in claims
            ):
                claims.append({
                    "text": claim_text,
                    "type": "percentage",
                    "start": match.start(),
                    "end": match.end(),
                })

        return claims

    @staticmethod
    def _normalize_financial_text(text: str) -> str:
        """Normalize financial text for claim comparison."""
        if not text:
            return ""
        text = text.lower()
        text = re.sub(r"₹|rs\.?|inr", "rupees ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def _is_claim_supported(
        self,
        claim_text: str,
        context_text: str,
    ) -> bool:
        """
        Check if a financial claim is supported by context.

        Args:
            claim_text: The claim text to validate.
            context_text: The retrieved context text.

        Returns:
            True if claim appears to be supported by context.
        """
        # Normalize both texts for comparison
        claim_normalized = self._normalize_financial_text(claim_text)
        context_normalized = self._normalize_financial_text(context_text)

        # Check if the exact claim text appears in context
        if claim_normalized in context_normalized:
            return True

        # Check if key components of the claim appear in context
        claim_numbers = re.findall(r"\d+(?:\.\d+)?", claim_text)
        if claim_numbers:
            for number in claim_numbers:
                if number not in context_normalized:
                    return False  # Number not found in context
            return True  # All numbers found in context

        # If no numbers, check for key terms
        claim_words = set(claim_normalized.split())
        context_words = set(context_normalized.split())
        if claim_words and context_words:
            overlap = len(claim_words.intersection(context_words)) / len(claim_words)
            return overlap >= 0.5  # At least 50% word overlap

        return False

    def _check_missing_conditions(
        self,
        question: str,
        answer: str,
        context_text: str,
    ) -> List[Dict[str, Any]]:
        """
        Check if question conditions are addressed in answer.

        Args:
            question: Customer question.
            answer: LLM-generated answer.
            context_text: Retrieved context text.

        Returns:
            List of validation issues for missing conditions.
        """
        if not question or not answer or not context_text:
            return []
        q = question.lower()
        a = answer.lower()
        q_terms = {w for w in re.findall(r"[a-z]{3,}", q)}
        condition_re = re.compile(
            r"(?:not\s+permitted|not\s+allowed|prohibited|strictly\s+forbidden|"
            r"only\s+after|only\s+if|subject\s+to|waived\s+if|waived\s+at)", re.I
        )
        issues = []
        seen = set()
        # Sentences/lines are intentionally conservative: this flags explicit
        # prohibitions and eligibility/waiver boundaries, not every number in a table.
        for line in re.split(r"(?<=[.!?])\s+|\n|\u2022", context_text):
            line = re.sub(r"\s+", " ", line).strip(" -\t")
            if not line or not condition_re.search(line):
                continue
            low = line.lower()
            overlap = q_terms.intersection(re.findall(r"[a-z]{3,}", low))
            if not overlap:
                continue
            cue_match = condition_re.search(low)
            condition_tail = low[cue_match.start():] if cue_match else low
            numbers = re.findall(r"\b\d+(?:\.\d+)?\b", condition_tail)
            is_prohibition = bool(re.search(r"not\s+permitted|not\s+allowed|prohibited|strictly\s+forbidden", condition_tail))
            covered = (not is_prohibition or bool(re.search(r"not\s+permitted|not\s+allowed|prohibited|forbidden|cannot", a)))
            if numbers and any(n not in re.findall(r"\d+(?:\.\d+)?", a) for n in numbers):
                covered = False
            if covered:
                continue
            identity = re.sub(r"\W+", " ", low)[:180]
            if identity in seen:
                continue
            seen.add(identity)
            issues.append({
                "type": "missing_material_condition",
                "condition": line[:240],
                "reason": "Retrieved policy evidence contains a relevant restriction or boundary not reflected in the answer.",
                "severity": "high",
            })
            if len(issues) >= 4:
                break
        return issues

    def get_validation_summary(self, validation_result: Dict[str, Any]) -> str:
        """
        Generate a human-readable validation summary.

        Args:
            validation_result: Validation result dictionary.

        Returns:
            Human-readable summary string.
        """
        lines = []
        lines.append(f"Validation Status: {'PASSED' if validation_result['is_valid'] else 'FAILED'}")
        lines.append(f"Confidence Score: {validation_result['confidence_score']:.2f}")
        lines.append(f"Total Claims: {validation_result['total_claims']}")
        lines.append(f"Validated Claims: {validation_result['validated_count']}")
        lines.append(f"Unvalidated Claims: {len(validation_result['unvalidated_claims'])}")

        if validation_result['validation_issues']:
            lines.append("\nIssues:")
            for issue in validation_result['validation_issues']:
                lines.append(f"  - {issue.get('type', 'unknown')}: {issue.get('claim', issue.get('condition', 'Unknown'))}")

        return "\n".join(lines)


if __name__ == "__main__":
    # Quick test
    validator = FinancialAnswerValidator()

    # Synthetic values only; do not use supplied FinBase policy facts in examples.
    question = "What is the example service fee?"
    answer = "The example fee is 4% plus tax if closed before 30 days."
    context = "The example fee is 2% plus tax if closed before 60 days."

    result = validator.validate_answer(question, answer, context)
    print(f"Valid: {result['is_valid']}")
    print(f"Confidence: {result['confidence_score']:.2f}")
    print(f"Issues: {result['validation_issues']}")
    print(f"Validated: {len(result['validated_claims'])}")
    print(f"Unvalidated: {len(result['unvalidated_claims'])}")
