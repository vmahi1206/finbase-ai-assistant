import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.answer_validator import FinancialAnswerValidator
from app.services.condition_aware_expander import ConditionAwareEvidenceExpander
from app.services.context_builder import ContextBuilder
from app.services.result_deduplicator import ResultDeduplicator


def test_condition_companion_selects_same_document_restriction_only():
    # Synthetic fixture: values are invented to exercise condition matching.
    primary = [{"chunk_id": "fee", "source_filename": "synthetic-example.txt", "category": "Example", "text": "Demo service fee is 4% before completing 30 days."}]
    chunks = primary + [
        {"chunk_id": "lock", "source_filename": "synthetic-example.txt", "category": "Example", "text": "Demo service fee is strictly not permitted within the initial 3 days from activation."},
        {"chunk_id": "other", "source_filename": "other-example.txt", "category": "Other", "text": "Transfers are not permitted within 2 days."},
    ]
    result = ConditionAwareEvidenceExpander().select("demo service fee", primary, chunks)
    assert [x["chunk_id"] for x in result] == ["lock"]
    assert result[0]["condition_companion"] is True


def test_condition_companion_does_not_substitute_unrelated_card_fee_for_cashback():
    primary = [{"chunk_id": "card", "source_filename": "synthetic-card.txt", "category": "Credit Cards", "text": "Demo card rewards information."}]
    candidates = primary + [{"chunk_id": "apr", "source_filename": "synthetic-card.txt", "category": "Credit Cards", "text": "Credit card finance rate applies to an example unpaid balance."}]
    assert ConditionAwareEvidenceExpander().select("What is the demo credit card cashback rate?", primary, candidates) == []


def test_validator_flags_omitted_material_foreclosure_restriction():
    context = "Demo service fee is 4% before completing 30 days. Full service closure is strictly not permitted within the initial 3 days from activation."
    validator = FinancialAnswerValidator()
    missing = validator.validate_answer("What is the demo service fee?", "4% before 30 days.", context)
    complete = validator.validate_answer("What is the demo service fee?", "4% before 30 days. Full service closure is not permitted during the initial 3 days.", context)
    assert missing["missing_conditions"]
    assert not complete["missing_conditions"]


def test_unverified_page_is_not_rendered_in_context_header():
    result = ContextBuilder().build_context([{"chunk_id": "x", "source_filename": "sample.pdf", "page_start": 1, "page_verified": False, "text": "Policy evidence."}])
    assert "Page:" not in result["context_text"]
    verified = ContextBuilder().build_context([{"chunk_id": "y", "source_filename": "sample.pdf", "page_start": 7, "page_verified": True, "text": "Policy evidence."}])
    assert "Page: 7" in verified["context_text"]


def test_faq_page_merge_keeps_raw_pages_separate_from_verified_pages():
    text = "Q001: Synthetic fee example. A service charge applies to eligible demo accounts."
    rows = [
        {"chunk_id": "raw", "source_filename": "synthetic-card.txt", "source_pages": [1], "page_verified": False, "content_type": "faq", "text": text},
        {"chunk_id": "resolved", "source_filename": "synthetic-card.txt", "source_pages": [9], "verified_source_pages": [9], "page_verified": True, "content_type": "faq", "text": text},
    ]
    merged, _ = ResultDeduplicator().deduplicate(rows)
    assert len(merged) == 1
    assert merged[0]["source_pages"] == [1, 9]
    assert merged[0]["verified_source_pages"] == [9]
