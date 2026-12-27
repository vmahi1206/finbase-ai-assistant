"""
Document Deduplicator for FinBase Financial RAG System

Handles near-duplicate passages and repeated FAQ content in retrieval results.

Preserves distinct financial conditions even when text is highly similar
(e.g., before 24 months vs after 24 months must not be deduplicated).

Preserves alternative source references when duplicate passages appear
in different locations.
"""

import hashlib
import re
from typing import Any, Dict, List, Optional, Set, Tuple


class ResultDeduplicator:
    """
    Document deduplicator for RAG retrieval results.

    Implements:
    - Exact normalized text duplicate detection
    - Near-duplicate detection using character overlap similarity
    - Source-aware duplicate grouping
    - Deterministic representative selection

    Preserves distinct financial conditions even when text is highly similar.
    """

    def __init__(
        self,
        exact_duplicate_threshold: float = 1.0,
        near_duplicate_threshold: float = 0.85,
        preserve_conditions: bool = True,
        enable_template_dedup: bool = True,
        template_token_overlap_threshold: float = 0.72,
    ):
        """
        Initialize the document deduplicator.

        Args:
            exact_duplicate_threshold: Similarity threshold for exact duplicates (0-1).
            near_duplicate_threshold: Similarity threshold for near-duplicates (0-1).
            preserve_conditions: Whether to preserve chunks with different
                financial conditions even if text is similar.
        """
        self.exact_duplicate_threshold = exact_duplicate_threshold
        self.near_duplicate_threshold = near_duplicate_threshold
        self.preserve_conditions = preserve_conditions
        self.enable_template_dedup = enable_template_dedup
        self.template_token_overlap_threshold = template_token_overlap_threshold

    def deduplicate(
        self,
        results: List[Dict[str, Any]],
        text_field: str = "text",
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Deduplicate retrieval results.

        Args:
            results: List of result dictionaries, each containing text and metadata.
            text_field: Key in each result dict containing the text content.

        Returns:
            Tuple of (deduplicated_results, stats) where stats contains
            information about duplicates removed.
        """
        if not results:
            return [], {"duplicates_removed": 0, "exact_duplicates": 0, "near_duplicates": 0}

        raw_count = len(results)
        if self.enable_template_dedup:
            results, template_stats = self._collapse_faq_templates(results, text_field)
        else:
            template_stats = {"template_duplicates_removed": 0}

        # First pass: exact duplicate detection
        exact_dupes: Dict[str, List[int]] = {}  # normalized_text -> [indices]
        for i, result in enumerate(results):
            text = result.get(text_field, "")
            normalized = self._normalize_text(text)
            if normalized not in exact_dupes:
                exact_dupes[normalized] = []
            exact_dupes[normalized].append(i)

        # Second pass: near-duplicate detection for non-exact duplicates
        # Group by normalized text similarity
        near_dupe_groups: List[List[int]] = []
        used_indices: Set[int] = set()

        # First, mark exact duplicates
        exact_dup_indices: Set[int] = set()
        for normalized, indices in exact_dupes.items():
            if len(indices) > 1:
                # Keep first, mark rest as exact duplicates
                for idx in indices[1:]:
                    exact_dup_indices.add(idx)
                used_indices.update(indices)

        # Now find near-duplicates among remaining indices
        remaining_indices = [i for i in range(len(results)) if i not in used_indices]

        for i in remaining_indices:
            if i in used_indices:
                continue
            text_i = results[i].get(text_field, "")
            norm_i = self._normalize_text(text_i)

            # Check against existing near-dupe groups
            matched_group = None
            for group in near_dupe_groups:
                rep_idx = group[0]
                text_rep = results[rep_idx].get(text_field, "")
                norm_rep = self._normalize_text(text_rep)
                similarity = self._text_similarity(norm_i, norm_rep)
                if similarity >= self.near_duplicate_threshold:
                    matched_group = group
                    break

            if matched_group is not None:
                matched_group.append(i)
                used_indices.add(i)
            else:
                near_dupe_groups.append([i])
                used_indices.add(i)

        # Build deduplicated results
        deduped_results: List[Dict[str, Any]] = []
        exact_dup_count = 0
        near_dup_count = 0

        # Process only multi-item exact duplicate groups here.
        # Single occurrences are handled by near_dupe_groups below.
        for normalized, indices in exact_dupes.items():
            if len(indices) > 1:
                # Multiple exact duplicates - keep first, merge source refs
                representative = dict(results[indices[0]])
                # Collect all source references
                all_sources = set()
                all_pages = set()
                verified_pages = set()
                for idx in indices:
                    result = results[idx]
                    src = result.get("source_filename", "")
                    if src:
                        all_sources.add(src)
                    pages = result.get("source_pages", [])
                    if isinstance(pages, list):
                        all_pages.update(pages)
                    elif isinstance(pages, str):
                        try:
                            import json as _json
                            pages_list = _json.loads(pages)
                            all_pages.update(pages_list)
                        except Exception:
                            pass
                    verified_pages.update(result.get("verified_source_pages", []))

                representative["source_filename"] = list(all_sources)[0] if all_sources else ""
                representative["source_pages"] = sorted(list(all_pages)) if all_pages else []
                representative["verified_source_pages"] = sorted(verified_pages)
                representative["page_verified"] = bool(verified_pages)
                deduped_results.append(representative)
                exact_dup_count += len(indices) - 1

        # Process near-duplicate groups
        for group in near_dupe_groups:
            if len(group) == 1:
                # Single occurrence in near-dup group, keep as-is
                deduped_results.append(results[group[0]])
            else:
                # Multiple near-duplicates - keep first, check if conditions differ
                representative = dict(results[group[0]])
                # Check if conditions differ between near-duplicates
                if self.preserve_conditions:
                    # Check if any near-duplicate has different conditions
                    rep_text = results[group[0]].get(text_field, "")
                    has_diff_condition = False
                    for idx in group[1:]:
                        other_text = results[idx].get(text_field, "")
                        if self._has_different_conditions(rep_text, other_text):
                            has_diff_condition = True
                            break

                    if has_diff_condition:
                        # Keep all near-duplicates with different conditions
                        for idx in group:
                            deduped_results.append(results[idx])
                    else:
                        # Keep first only
                        deduped_results.append(representative)
                        near_dup_count += len(group) - 1
                else:
                    deduped_results.append(representative)
                    near_dup_count += len(group) - 1

        # Sort by original order to maintain some stability
        # (We can't easily restore original order since we're merging, so just return)

        stats = {
            "duplicates_removed": exact_dup_count + near_dup_count + template_stats["template_duplicates_removed"],
            "exact_duplicates": exact_dup_count,
            "near_duplicates": near_dup_count,
            "template_duplicates_removed": template_stats["template_duplicates_removed"],
            "original_count": raw_count,
            "deduplicated_count": len(deduped_results),
        }

        return deduped_results, stats

    def _faq_template(self, text: str) -> str:
        """Strip synthetic FAQ identifiers and clause codes to expose repeated template text."""
        t = text or ""
        t = re.sub(r"^Q\d+:\s*", "", t)
        t = re.sub(r"\([^)]*(?:query|inquiry)\s*\d+\)", "", t, flags=re.IGNORECASE)
        t = re.sub(r"\[Reference[^\]]*\]", "", t, flags=re.IGNORECASE)
        t = re.sub(r"(?:Product code|Calibrated under|Risk-o-meter|Tax implication|Verification reference)\s*:[^\n]*", "", t, flags=re.IGNORECASE)
        t = re.sub(r"Clause\s+[A-Z]+-\d+", "CLAUSE", t, flags=re.IGNORECASE)
        return self._normalize_text(t)

    @staticmethod
    def _financial_signature(text: str) -> tuple:
        """Capture verified financial amounts/percentages and conditions, ignoring synthetic IDs."""
        t = (text or "").lower()
        # Only currency-prefixed amounts and percentages (ignore Q numbers, clause codes, dates)
        raw_amounts = re.findall(
            r"(?:₹|[In]|rs\.?|inr)\s?(\d[\d,]*(?:\.\d+)?)|\b(\d+(?:\.\d+)?)%",
            t,
        )
        amounts = tuple(sorted({(a or b).replace(",", "") for a, b in raw_amounts}))
        conditions = tuple(
            sorted(
                kw for kw in [
                    "minimum", "maximum", "before", "after", "first", "subsequent",
                    "senior citizen", "neo", "luxe", "metal", "gst", "waived",
                    "eligibility", "exclusion", "penalty", "cashback", "foreclosure",
                    "annual fee", "joining fee", "24 hours", "24 months", "48 hours",
                ]
                if re.search(r"\b" + re.escape(kw) + r"\b", t)
            )
        )
        return (amounts, conditions)

    def _collapse_faq_templates(
        self,
        results: List[Dict[str, Any]],
        text_field: str,
    ) -> tuple:
        """Collapse repeated FAQ template passages while preserving distinct financial conditions."""
        kept: List[Dict[str, Any]] = []
        seen: List[Dict[str, Any]] = []
        removed = 0

        for result in results:
            text = result.get(text_field, "")
            if result.get("content_type") != "faq" or not text:
                kept.append(result)
                continue
            template = self._faq_template(text)
            signature = self._financial_signature(template)
            words = set(template.split())
            duplicate_of = None
            for entry in seen:
                if entry["signature"] != signature:
                    continue
                overlap = len(words & entry["words"]) / max(1, len(words | entry["words"]))
                if template == entry["template"] or overlap >= self.template_token_overlap_threshold:
                    duplicate_of = entry
                    break
            if duplicate_of is not None:
                # Preserve alternative source references on representative
                rep = duplicate_of["result"]
                rep_pages = list(rep.get("source_pages", []))
                new_pages = result.get("source_pages", [])
                if isinstance(new_pages, list):
                    for p in new_pages:
                        if p not in rep_pages:
                            rep_pages.append(p)
                rep["source_pages"] = rep_pages
                verified = set(rep.get("verified_source_pages", []))
                verified.update(result.get("verified_source_pages", []))
                rep["verified_source_pages"] = sorted(verified)
                rep["page_verified"] = bool(verified)
                rep.setdefault("duplicate_source_ids", []).append(result.get("chunk_id", ""))
                removed += 1
            else:
                entry = {"template": template, "signature": signature, "words": words, "result": result}
                seen.append(entry)
                kept.append(result)

        return kept, {"template_duplicates_removed": removed}

    def _normalize_text(self, text: str) -> str:
        """Normalize text for duplicate detection."""
        if not text:
            return ""
        # Lowercase, remove extra whitespace, remove punctuation
        text = text.lower()
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"[^\w\s]", "", text)
        return text.strip()

    def _text_similarity(self, text1: str, text2: str) -> float:
        """
        Compute character overlap similarity between two texts.

        Uses Jaccard similarity on character 3-grams.
        """
        if not text1 or not text2:
            return 0.0

        # Get character 3-grams
        grams1 = set(self._get_ngrams(text1, 3))
        grams2 = set(self._get_ngrams(text2, 3))

        if not grams1 or not grams2:
            return 0.0

        intersection = len(grams1 & grams2)
        union = len(grams1 | grams2)

        if union == 0:
            return 0.0

        return intersection / union

    def _get_ngrams(self, text: str, n: int) -> List[str]:
        """Get character n-grams from text."""
        if len(text) < n:
            return [text]
        return [text[i:i+n] for i in range(len(text) - n + 1)]

    def _has_different_conditions(self, text1: str, text2: str) -> bool:
        """
        Check if two texts have different financial conditions.

        Looks for condition keywords like before, after, first, subsequent,
        minimum, maximum, etc. in both texts and checks if they differ.
        """
        condition_keywords = [
            "before", "after", "first", "subsequent", "minimum", "maximum",
            "within", "not", "except", "above", "below", "over", "under",
        ]

        text1_lower = text1.lower()
        text2_lower = text2.lower()

        conditions1 = set()
        conditions2 = set()

        for keyword in condition_keywords:
            if re.search(r"\b" + keyword + r"\b", text1_lower):
                conditions1.add(keyword)
            if re.search(r"\b" + keyword + r"\b", text2_lower):
                conditions2.add(keyword)

        # Also check for numerical conditions (amounts, percentages)
        amounts1 = set(re.findall(r"\d+(?:\.\d+)?%?", text1_lower))
        amounts2 = set(re.findall(r"\d+(?:\.\d+)?%?", text2_lower))

        # If conditions sets differ, they're different
        if conditions1 != conditions2:
            return True

        # If amounts differ significantly, they might be different conditions
        if amounts1 != amounts2:
            # Check if the numeric values are different
            nums1 = set(re.findall(r"\d+(?:\.\d+)?", text1_lower))
            nums2 = set(re.findall(r"\d+(?:\.\d+)?", text2_lower))
            if nums1 != nums2:
                return True

        return False


if __name__ == "__main__":
    # Quick test
    dedup = ResultDeduplicator()

    results = [
        {"id": "1", "text": "Synthetic service fee applies before the example period", "source": "doc1"},
        {"id": "2", "text": "Synthetic service fee applies before the example period", "source": "doc2"},  # Exact duplicate
        {"id": "3", "text": "Synthetic service fee applies after the example period", "source": "doc1"},  # Different condition
        {"id": "4", "text": "Synthetic account example has an annual interest term", "source": "doc1"},
        {"id": "5", "text": "Synthetic account example has an annual interest term", "source": "doc2"},  # Exact duplicate
    ]

    deduped, stats = dedup.deduplicate(results)
    print(f"Original: {len(results)}, Deduplicated: {len(deduped)}")
    print(f"Stats: {stats}")
    for r in deduped:
        print(f"  {r['id']}: {r['text'][:60]}")
