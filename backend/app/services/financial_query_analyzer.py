"""
Financial Query Analyzer for FinBase Financial RAG System

Implements lightweight, explainable query analysis for financial customer
support questions. Identifies product names, variants, financial categories,
currency amounts, percentages, time periods, conditions, negations, and other
financial qualifiers to support query expansion, relevance scoring, and
document filtering.

Designed for Python 3.11 with no external NLP dependencies - uses regex-based
pattern matching for transparency and explainability.
"""

import re
import sys
from typing import Any, Dict, List, Optional, Set, Tuple


class FinancialQueryAnalyzer:
    """
    Analyzes financial customer support queries to identify:

    - Product names and variants (FD, UPI, Credit Card, Savings, Personal Loan, KYC)
    - Financial categories
    - Currency amounts (₹1,000, $5,000)
    - Percentages (3.50%, 18%)
    - Time periods (24 months, 3 years)
    - Minimum and maximum conditions
    - Before and after conditions
    - First and subsequent periods
    - Eligibility conditions
    - Negation words (not, except, without)
    - GST and fee distinctions
    """

    def __init__(self):
        # Product name patterns
        self.product_patterns = {
            "fixed_deposit": [
                r"\bfixed deposit\b", r"\bfd\b", r"\bfixed deposit\b",
            ],
            "upi": [
                r"\bupi\b", r"\bunified payments interface\b",
            ],
            "credit_card": [
                r"\bcredit card\b", r"\bcc\b",
            ],
            "savings_account": [
                r"\bsavings account\b", r"\bsavings\b",
            ],
            "personal_loan": [
                r"\bpersonal loan\b", r"\bloan\b",
            ],
            "kyc": [
                r"\bkyc\b", r"\bknow your customer\b",
            ],
        }

        # Product variant patterns
        self.variant_patterns = {
            "neo": [r"\bneo\b"],
            "luxe": [r"\bluxe\b"],
            "metal": [r"\bmetal\b"],
            "regular": [r"\bregular\b"],
            "senior": [r"\bsenior\b", r"\bsenior citizen\b"],
        }

        # Financial category patterns
        self.category_patterns = {
            "fixed_deposits": [r"\bfixed deposit\b", r"\bfd\b"],
            "payments_upi": [r"\bu\b|\bupi\b", r"\bpayment\b"],
            "credit_cards": [r"\bcredit card\b"],
            "savings_accounts": [r"\bsavings account\b"],
            "personal_loans": [r"\bpersonal loan\b", r"\bloan\b"],
            "kyc_security": [r"\bkyc\b", r"\bsecurity\b", r"\bcompliance\b"],
        }

        # Currency amount patterns (Indian format)
        self.currency_patterns = [
            r"₹\s?[\d,]+(?:\.\d+)?",  # ₹1,000, ₹1,00,000
            r"\$\s?[\d,]+(?:\.\d+)?",  # $5,000
            r"€\s?[\d,]+(?:\.\d+)?",  # €1,000
            r"₹?\s?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?",  # Indian format without symbol
            r"\d+\.\d+%",  # 3.50%, 18%
            r"\d+%",  # 3%
        ]

        # Time period patterns
        self.time_period_patterns = [
            r"\d+\s*(?:months?|years?|days?|hours?|minutes?)",
            r"\b\d{1,2}\s*(?:months?|years?|days?|hours?)\b",
        ]

        # Condition patterns
        self.condition_patterns = {
            "before": [r"\bbefore\b"],
            "after": [r"\bafter\b"],
            "first": [r"\bfirst\b"],
            "subsequent": [r"\bsubsequent\b", r"\bnext\b"],
            "minimum": [r"\bminimum\b", r"\bmin\b"],
            "maximum": [r"\bmaximum\b", r"\bmax\b"],
            "within": [r"\bwithin\b"],
            "not": [r"\bnot\b"],
            "except": [r"\bexcept\b"],
            "plus": [r"\bplus\b"],
            "minus": [r"\bminus\b"],
        }

        # Negation patterns
        self.negation_patterns = [
            r"\bnot\b", r"\bno\b", r"\bnone\b", r"\bnever\b",
            r"\bnothing\b", r"\bneither\b", r"\bnor\b",
        ]

    def analyze(self, query: str) -> Dict[str, Any]:
        """
        Analyze a financial query and extract structured information.

        Args:
            query: User query string.

        Returns:
            Dictionary with analysis results including:
            - products: List of detected product categories
            - variants: List of detected product variants
            - categories: List of detected financial categories
            - amounts: List of detected currency amounts
            - percentages: List of detected percentages
            - time_periods: List of detected time periods
            - conditions: Dict of condition type -> list of matches
            - negations: List of detected negation words
            - has_negation: Boolean
            - complexity_score: Float 0-1 indicating query complexity
            - original_query: Original query string
        """
        query_lower = query.lower()

        # Detect products
        products = []
        for product, patterns in self.product_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query_lower):
                    products.append(product)
                    break

        # Detect variants
        variants = []
        for variant, patterns in self.variant_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query_lower):
                    variants.append(variant)
                    break

        # Detect categories
        categories = []
        for category, patterns in self.category_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query_lower):
                    categories.append(category)
                    break

        # Detect currency amounts
        amounts = []
        for pattern in self.currency_patterns:
            matches = re.findall(pattern, query)
            amounts.extend(matches)

        # Detect time periods
        time_periods = []
        for pattern in self.time_period_patterns:
            matches = re.findall(pattern, query, flags=re.IGNORECASE)
            time_periods.extend(matches)

        # Detect conditions
        conditions = {}
        for condition, patterns in self.condition_patterns.items():
            matches = []
            for pattern in patterns:
                found = re.findall(pattern, query, flags=re.IGNORECASE)
                matches.extend(found)
            if matches:
                conditions[condition] = matches

        # Detect negations
        negations = []
        for pattern in self.negation_patterns:
            matches = re.findall(pattern, query, flags=re.IGNORECASE)
            negations.extend(matches)

        # Calculate complexity score
        complexity = self._calculate_complexity(
            products, variants, categories, amounts, time_periods,
            conditions, negations, query
        )

        return {
            "original_query": query,
            "products": products,
            "variants": variants,
            "categories": categories,
            "amounts": amounts,
            "percentages": [a for a in amounts if "%" in a],
            "time_periods": time_periods,
            "conditions": conditions,
            "negations": negations,
            "has_negation": len(negations) > 0,
            "complexity_score": complexity,
        }

    def _calculate_complexity(
        self,
        products: List[str],
        variants: List[str],
        categories: List[str],
        amounts: List[str],
        time_periods: List[str],
        conditions: Dict[str, List[str]],
        negations: List[str],
        query: str,
    ) -> float:
        """
        Calculate a complexity score (0.0 to 1.0) for the query.

        Higher scores indicate more complex queries with multiple conditions,
        multiple products, negations, etc.
        """
        score = 0.0

        # Base score for having any query
        if query.strip():
            score += 0.1

        # Product complexity
        if len(products) > 1:
            score += 0.2
        elif len(products) == 1:
            score += 0.1

        # Variant specificity
        if len(variants) > 0:
            score += 0.1

        # Multiple categories
        if len(categories) > 1:
            score += 0.1

        # Financial amounts
        if len(amounts) > 0:
            score += 0.1

        # Time periods
        if len(time_periods) > 0:
            score += 0.1

        # Conditions
        if len(conditions) > 0:
            score += 0.15

        # Multiple conditions
        if len(conditions) > 1:
            score += 0.1

        # Negations
        if len(negations) > 0:
            score += 0.1

        # Cap at 1.0
        return min(score, 1.0)

    def get_product_variant_combinations(
        self, analysis: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Generate product-variant combinations from analysis results.

        Useful for targeting specific product-variant combinations in retrieval.

        Args:
            analysis: Analysis result from analyze().

        Returns:
            List of dicts with product and variant combinations.
        """
        products = analysis.get("products", [])
        variants = analysis.get("variants", [])

        combinations = []
        if products and variants:
            for product in products:
                for variant in variants:
                    combinations.append({
                        "product": product,
                        "variant": variant,
                        "query_terms": [product, variant],
                    })
        elif products:
            for product in products:
                combinations.append({
                    "product": product,
                    "variant": None,
                    "query_terms": [product],
                })
        elif variants:
            for variant in variants:
                combinations.append({
                    "product": None,
                    "variant": variant,
                    "query_terms": [variant],
                })

        return combinations


if __name__ == "__main__":
    # Quick test
    analyzer = FinancialQueryAnalyzer()

    test_queries = [
        "What is the foreclosure charge if I close my personal loan after 24 months?",
        "What is the UPI limit during the first 24 hours after PIN reset?",
        "What is the annual fee for Metal credit card?",
        "What is the minimum fixed deposit amount for senior citizens?",
        "What are the personal loan processing fees excluding GST?",
    ]

    for query in test_queries:
        result = analyzer.analyze(query)
        print(f"\nQuery: {query}")
        print(f"  Products: {result['products']}")
        print(f"  Variants: {result['variants']}")
        print(f"  Categories: {result['categories']}")
        print(f"  Amounts: {result['amounts']}")
        print(f"  Time periods: {result['time_periods']}")
        print(f"  Conditions: {result['conditions']}")
        print(f"  Negations: {result['negations']}")
        print(f"  Complexity: {result['complexity_score']:.2f}")