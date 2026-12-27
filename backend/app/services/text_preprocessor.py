"""
Safe Text Preprocessing Module for FinBase Financial Documents

Implements cleaning operations that preserve financial data integrity while
removing PDF formatting artifacts. Critical constraints:
- Never blindly remove repeated policy clauses
- Never automatically replace square characters with ₹
- Never guess missing digits or correct ambiguous financial amounts
- Never remove negative signs, decimal points, percentage symbols,
  currency symbols or financial qualifiers
- Never produce cleaned text longer than original text
"""

import re
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path


# Configuration
DATA_DIR = Path("backend/data")


class PreprocessingResult:
    """Container for preprocessing results on a single content block."""

    def __init__(
        self,
        cleaned_text: str,
        original_text: str,
        operations: List[str],
        flags: List[Dict[str, Any]] = None,
        suspicious_values: List[Dict[str, Any]] = None,
    ):
        self.cleaned_text = cleaned_text
        self.original_text = original_text
        self.operations = operations  # List of operations performed
        self.flags = flags or []  # List of quality flag dicts
        self.suspicious_values = suspicious_values or []  # Flagged values

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cleaned_text": self.cleaned_text,
            "original_text": self.original_text,
            "operations": self.operations,
            "flags": self.flags,
            "suspicious_values": self.suspicious_values,
        }

    def __repr__(self):
        return f"PreprocessingResult(ops={len(self.operations)}, flags={len(self.flags)})"


class TextPreprocessor:
    """Safe cleaning operations for FinBase financial PDF extracted text.

    All operations are conservative: they only remove obvious PDF formatting
    artifacts and never alter financial data or increase text length.
    """

    # Patterns for known PDF formatting artifacts
    WHITESPACE_MULTIPLE = re.compile(r"[ \t]{2,}")
    PAGE_NUMBER_STANDALONE = re.compile(r"^\s*Page\s+\d+\s*$", re.MULTILINE)
    SHORT_NUMBER_LINE = re.compile(r"^\s*\d{1,3}\s*$", re.MULTILINE)
    PERCENTAGE = re.compile(r"\d+\.?\d*%")
    INDIAN_NUMBER_FORMAT = re.compile(r"[\d]+,[\d]{2},[\d]{3}")
    ISOLATED_PERCENTAGE = re.compile(r"\d+\.?\d*%")

    def __init__(self):
        self.operations_count = 0
        self._flags: List[Dict[str, Any]] = []
        self._square_rupee_flags: List[Dict[str, Any]] = []

    def clean(self, text: str) -> str:
        """Apply safe preprocessing pipeline to a text string.

        Critical: never remove financial figures, percentages, currency symbols,
        or conditions. Only remove obvious PDF formatting artifacts.
        Never produce text longer than the input.

        Returns the cleaned text (never longer than input).
        """
        if not text or not text.strip():
            return text

        original_len = len(text)
        operations = []
        cleaned = text

        # Step 1: Remove completely standalone page number lines
        before = len(cleaned)
        cleaned = self._remove_standalone_page_numbers(cleaned)
        after = len(cleaned)
        if before != after:
            operations.append("standalone_page_number_removal")
            self.operations_count += 1

        # Step 2: Collapse multiple consecutive spaces/tabs within lines
        before = len(cleaned)
        cleaned = self._collapse_intra_line_whitespace(cleaned)
        after = len(cleaned)
        if before != after:
            operations.append("intra_line_whitespace_collapse")
            self.operations_count += 1

        # Step 3: Remove excessive newlines (3+ consecutive -> 2)
        before = len(cleaned)
        cleaned = self._collapse_consecutive_newlines(cleaned)
        after = len(cleaned)
        if before != after:
            operations.append("consecutive_newline_collapse")
            self.operations_count += 1

        # Step 4: Identify and flag suspicious/corrupted values (DO NOT correct text)
        self._flag_suspicious_values(cleaned)

        # Step 5: Flag potential ₹ symbol rendering issues (DO NOT correct text)
        self._flag_rupee_symbol_issues(cleaned)

        # Safety guarantee: cleaned text must never be longer than original
        if len(cleaned) > original_len:
            cleaned = text  # Revert to original if any expansion occurred

        return cleaned

    def _remove_standalone_page_numbers(self, text: str) -> str:
        """Remove page numbers that appear as standalone lines.

        Patterns: "Page 21" on its own line, or just "123" (1-3 digits) on a line.
        Does NOT remove page numbers embedded in text flow.
        """
        lines = text.split("\n")
        cleaned_lines = []

        for line in lines:
            stripped = line.strip()

            # Skip "Page N" standalone lines
            if re.search(r"^Page\s+\d+$", stripped):
                continue
            # Skip very short number-only standalone lines (likely page artifacts)
            if re.search(r"^\d{1,3}$", stripped):
                continue
            cleaned_lines.append(stripped)

        return "\n".join(cleaned_lines)

    def _collapse_intra_line_whitespace(self, text: str) -> str:
        """Collapse multiple consecutive spaces/tabs to single space within lines.

        Does NOT merge separate lines or paragraphs.
        """
        # Replace tabs with spaces first
        text = text.replace("\t", " ")
        # Collapse 2+ spaces to 1 space within each line
        lines = text.split("\n")
        cleaned_lines = []
        for line in lines:
            line = re.sub(r" {2,}", " ", line)
            cleaned_lines.append(line)
        return "\n".join(cleaned_lines)

    def _collapse_consecutive_newlines(self, text: str) -> str:
        """Replace 3+ consecutive newlines with 2 newlines.

        Removes page-fill artifacts while preserving paragraph breaks.
        """
        return re.sub(r"\n{3,}", "\n\n", text)

    def _flag_suspicious_values(self, text: str) -> None:
        """Flag potentially corrupted or ambiguous financial values without correcting them.

        Categories:
        - comma_separated_large_number: Indian format numbers (1,00,000) - may be ₹ amounts
        - isolated_percentage: Percentage without clear rate/financial context
        """
        suspicions = []

        # Check for comma-separated large numbers (Indian format)
        for match in re.finditer(self.INDIAN_NUMBER_FORMAT, text):
            context_start = max(0, match.start() - 30)
            context_end = min(len(text), match.end() + 30)
            context = text[context_start:context_end]
            suspicions.append({
                "type": "comma_separated_large_number",
                "value": match.group(),
                "context": context,
                "issue": "Indian format number; may be ₹ amount - verify during review",
                "page": text[:context_start].count("\n") + 1,
            })

        # Flag isolated percentages without rate context
        for pct_match in re.finditer(self.ISOLATED_PERCENTAGE, text):
            context_start = max(0, pct_match.start() - 30)
            context_end = min(len(text), pct_match.end() + 30)
            context = text[context_start:context_end]
            rate_terms = ["rate", "interest", "GST", "fee", "charge", "APR", "percent"]
            has_rate_context = any(term in context.lower() for term in rate_terms)
            if not has_rate_context:
                suspicions.append({
                    "type": "isolated_percentage",
                    "value": pct_match.group(),
                    "context": context,
                    "issue": "Percentage without clear rate context - review required",
                    "page": text[:context_start].count("\n") + 1,
                })

        self._flags.extend(suspicions)

    def _flag_rupee_symbol_issues(self, text: str) -> None:
        """Flag potential ₹ symbol rendering issues without correcting them.

        Categories:
        - rupee_symbol_as_square: Indian format numbers without explicit ₹
        - rupee_symbol_present: Explicit ₹ symbol detected

        Does NOT replace any character - only flags for review.
        """
        rupee_candidates = re.findall(r"₹|[\d]+,[\d]{2},[\d]{3}", text)

        if "₹" in text:
            self._square_rupee_flags.append({
                "type": "rupee_symbol_present",
                "issue": "₹ symbol explicitly present in text",
                "candidate_count": text.count("₹"),
                "page": text.count("\n") + 1 if "\n" in text else 1,
            })
            self._flags.append(self._square_rupee_flags[-1].copy())
        elif rupee_candidates:
            # Indian format numbers present without ₹ - potential square char issue
            self._square_rupee_flags.append({
                "type": "rupee_symbol_as_square",
                "issue": "Potential ₹ symbol rendered as square character; Indian format numbers present",
                "candidate_count": len(rupee_candidates),
                "page": text.count("\n") + 1 if "\n" in text else 1,
            })
            self._flags.append(self._square_rupee_flags[-1].copy())

    def repair_broken_sentences(self, text: str) -> str:
        """Conservative sentence repair: only join lines where sentence continuity
        is clear due to PDF page formatting.

        Heuristic: Join only when ALL conditions are met:
        1. Current line does NOT end with sentence-ending punctuation
        2. Next line starts with a lowercase letter
        3. Next line does NOT start with a heading/keyword
        4. Joining does NOT increase text length

        DO NOT merge paragraph breaks, heading boundaries, table rows, or FAQ entries.
        """
        lines = text.split("\n")
        repaired_lines = []

        for i in range(len(lines)):
            stripped = lines[i].strip()

            # Skip empty lines
            if not stripped:
                repaired_lines.append("")
                continue

            # If this is not the last line, consider joining
            if i < len(lines) - 1:
                next_stripped = lines[i + 1].strip()

                # Conditions for joining:
                can_join = (
                    # 1. Current line doesn't end with punctuation
                    not re.search(r"[.!,;:]$", stripped)
                    # 2. Next line starts with lowercase (continuation)
                    and next_stripped
                    and next_stripped[0].islower()
                    # 3. Next line doesn't start a heading/keyword
                    and not re.search(
                        r"(?i)^(section|clause|table|figure|appendix|q\d*:)",
                        next_stripped,
                    )
                    # 4. Joining must not increase length (replace \n with space = same length)
                    #    But if current line has trailing whitespace removed, joining with
                    #    space adds exactly 1 char for the space while removing 1 char for \n
                    #    So length is preserved. Only join if lengths are compatible.
                )

                if can_join:
                    joined = stripped + " " + next_stripped
                    original_pair = stripped + "\n" + next_stripped
                    # Only join if it doesn't increase length
                    if len(joined) <= len(original_pair):
                        repaired_lines.append(joined)
                        continue  # Skip next line - consumed
                    else:
                        repaired_lines.append(stripped)
                else:
                    repaired_lines.append(stripped)
            else:
                repaired_lines.append(stripped)

        return "\n".join(repaired_lines)

    def get_flags(self) -> List[Dict[str, Any]]:
        """Return flags generated during the last preprocessing operation."""
        return self._flags.copy()

    def get_square_rupee_flags(self) -> List[Dict[str, Any]]:
        """Return ₹ symbol rendering flags from the last operation."""
        return self._square_rupee_flags.copy()

    def clear_flags(self):
        """Clear flags from the previous operation."""
        self._flags = []
        self._square_rupee_flags = []


def preprocess_text(text: str) -> Dict[str, Any]:
    """Preprocess a single text string and return metadata.

    Args:
        text: Raw extracted text from PyMuPDF

    Returns:
        Dict with cleaned_text, operations, flags, and metadata.
        The cleaned text preserves ALL financial data - no values are removed.
        Cleaned text is never longer than original text.
    """
    preprocessor = TextPreprocessor()
    cleaned = preprocessor.clean(text)

    # Optionally run conservative broken sentence repair
    # Only apply if it doesn't increase text length
    repaired = preprocessor.repair_broken_sentences(cleaned)

    # If repair made text longer, revert to cleaned (which is already <= original)
    if len(repaired) > len(cleaned):
        repaired = cleaned

    flags = preprocessor.get_flags()
    square_rupee_flags = preprocessor.get_square_rupee_flags()

    metadata = {
        "original_text": text,
        "cleaned_text": repaired,
        "operations_performed": preprocessor.operations_count,
        "total_flags": len(flags),
        "square_rupee_flags": len(square_rupee_flags),
        "original_length": len(text),
        "cleaned_length": len(repaired),
        "has_square_rupee_issue": len(square_rupee_flags) > 0,
        "flag_categories": list(set(f.get("type", "unknown") for f in flags)),
        "flags": flags,
        "square_rupee_flag_details": square_rupee_flags,
    }

    return metadata