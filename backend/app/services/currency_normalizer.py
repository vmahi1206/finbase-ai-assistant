"""
Conservative Currency Glyph Normalization for FinBase Policy Context

Verified from original PDFs (PyMuPDF extracts ₹ as 'I', pdfplumber as 'n';
ground truth uses '₹'). This module ONLY normalizes a verified currency glyph
immediately preceding a numeric amount, and never replaces arbitrary letters.

Raw extracted text and indexed chunks are left unchanged.
"""

import re


# Matches verified currency-prefix substitutions before an amount, e.g. I1,000 / n50,00,000
_CURRENCY_PREFIX_AMOUNT = re.compile(
    r"(?<![A-Za-z0-9])(?:I|n)\s?(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d{3,}(?:\.\d+)?|\d{1,2}(?![A-Za-z]))(?!\w)"
)


def normalize_currency_in_context(text: str) -> str:
    """Normalize verified currency-prefix glyphs in LLM context text only."""
    if not text:
        return text
    return _CURRENCY_PREFIX_AMOUNT.sub(r"₹\1", text)


def normalize_amount_for_comparison(text: str) -> str:
    """Normalize currency representations for evaluation scoring only."""
    if not text:
        return ""
    s = normalize_currency_in_context(text)
    s = re.sub(r"(?:₹|INR|Rs\.?|rupees)\s?", "₹", s, flags=re.IGNORECASE)
    # Normalize Indian digit grouping: ₹1,00,000 / ₹1,000 / ₹1000 -> ₹100000 / ₹1000
    s = re.sub(r"₹(\d[\d,]*\d|\d)", lambda m: "₹" + m.group(1).replace(",", ""), s)
    return s
