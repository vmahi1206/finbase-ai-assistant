"""
Phase 7B Retrieval-Only Quality Experiments (no Gemini calls)

Compares configurations A-E on all 32 development questions using clearly
defined denominators. Writes backend/evaluation/phase7b_retrieval_experiments.json.

Usage:
    python -m backend.scripts.evaluate_retrieval_quality
"""

import json
import sys
import time
from pathlib import Path

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.services.rag_service_factory import build_rag_service
from app.services.result_deduplicator import ResultDeduplicator, ResultDeduplicator as DedupCls
from app.services.evidence_selector import EvidenceSelector
from app.services.context_builder import ContextBuilder
from app.services.page_metadata_resolver import get_resolver
from backend.scripts.scoring_utils import page_match


QUESTIONS = Path("backend/evaluation/retrieval_dev_questions.jsonl")
OUTPUT = Path("backend/evaluation/phase7b_retrieval_experiments.json")


def evidence_key_terms(question: dict):
    """Derive generic evidence-anchor terms from supporting_evidence (no answer hard-coding)."""
    ev = (question.get("supporting_evidence") or "").lower()
    words = [w for w in ev.replace(",", " ").replace(".", " ").split() if len(w) >= 6 and w.isalpha()]
    stop = {"under", "section", "account", "customers", "customer", "transaction", "specified", "different", "including", "through", "period", "applicable", "benefits", "verification", "required", "service"}
    terms = [w for w in words if w not in stop]
    return terms[:8]


def is_supporting_chunk(chunk: dict, question: dict) -> bool:
    """Check whether chunk text plausibly contains the documented supporting evidence."""
    text = (chunk.get("text") or "").lower()
    terms = evidence_key_terms(question)
    if not terms:
        return False
    return sum(1 for t in terms if t in text) >= max(2, len(terms) // 2)


def unique_template_ratio(chunks) -> float:
    if not chunks:
        return 0.0
    templates = {DedupCls._faq_template(DedupCls(), c.get("text", ""))[:100] for c in chunks}
    return 1.0 - len(templates) / len(chunks)


def run_config(components, questions, cfg: dict) -> dict:
    """Run one retrieval configuration over all questions."""
    rag = components["rag_service"]
    hybrid = components["hybrid_service"]
    reranker = components["reranker_service"]
    resolver = get_resolver()

    # Configure components per experiment
    rag.evidence_selector = EvidenceSelector(
        policy_section_bonus=cfg.get("policy_section_bonus", 0.0),
        intent_matching_enabled=cfg.get("intent_matching", False),
    )
    rag.result_deduplicator = ResultDeduplicator(
        enable_template_dedup=cfg.get("template_dedup", False)
    )
    rag.context_builder = ContextBuilder(
        max_context_chunks=cfg.get("max_context_chunks", 5),
        max_context_tokens=cfg.get("max_context_tokens", 1500),
    )

    per_q = []
    latencies = []
    for q in questions:
        t0 = time.time()
        ret = hybrid.retrieve(query=q["question"], top_k=cfg["candidate_pool"])
        candidates = [r.to_dict() for r in ret.results]
        if cfg.get("verified_pages", False):
            candidates = [resolver.apply(c) for c in candidates]
        if cfg.get("currency_norm", False):
            from app.services.currency_normalizer import normalize_currency_in_context
            for c in candidates:
                c["text"] = normalize_currency_in_context(c.get("text", ""))

        if cfg.get("rerank", False) and reranker:
            candidates = reranker.rerank_results(q["question"], candidates, top_k=cfg["candidate_pool"])

        if cfg.get("dedup", False):
            candidates, _ = rag.result_deduplicator.deduplicate(candidates)

        analysis = rag.financial_query_analyzer.analyze(q["question"])
        selected = rag.evidence_selector.select_evidence_for_question(
            q["question"], candidates, query_analysis=analysis
        )
        if cfg.get("context_expansion", False) and rag.context_expander:
            selected = rag.context_expander.expand(selected, rag._get_all_chunks())
        context = rag.context_builder.build_context(selected, question=q["question"])
        context_chunks = context["context_chunks"]
        latency = time.time() - t0
        latencies.append(latency)

        supports = [is_supporting_chunk(c, q) for c in candidates]
        first_rank = next((i + 1 for i, s in enumerate(supports) if s), None)
        context_supports = [is_supporting_chunk(c, q) for c in context_chunks]
        sources = [{"page_start": c.get("page_start"), "page_end": c.get("page_end"),
                    "source_pages": c.get("source_pages", [])} for c in context_chunks]

        per_q.append({
            "question_id": q["question_id"],
            "expected_source": q["expected_source_filename"],
            "expected_pages": q["expected_source_pages"],
            "document_hit": any(c.get("source_filename") == q["expected_source_filename"] for c in candidates),
            "exact_evidence_in_candidates": first_rank is not None,
            "exact_evidence_in_context": any(context_supports),
            "first_evidence_rank": first_rank,
            "reciprocal_rank": 1.0 / first_rank if first_rank else 0.0,
            "page_match": page_match(sources, q["expected_source_pages"]),
            "context_chunk_count": len(context_chunks),
            "relevant_context_chunks": sum(context_supports),
            "duplicate_context_ratio": unique_template_ratio(context_chunks),
            "latency_seconds": latency,
        })

    n = len(per_q)
    relevant_total = sum(x["relevant_context_chunks"] for x in per_q)
    context_total = sum(x["context_chunk_count"] for x in per_q)
    return {
        "config": cfg,
        "metrics": {
            "document_hit_rate": sum(x["document_hit"] for x in per_q) / n,
            "exact_evidence_candidate_rate": sum(x["exact_evidence_in_candidates"] for x in per_q) / n,
            "exact_evidence_context_rate": sum(x["exact_evidence_in_context"] for x in per_q) / n,
            "mrr": sum(x["reciprocal_rank"] for x in per_q) / n,
            "page_match_rate": sum(x["page_match"] for x in per_q) / n,
            "context_evidence_coverage": relevant_total / context_total if context_total else 0.0,
            "duplicate_context_ratio": sum(x["duplicate_context_ratio"] for x in per_q) / n,
            "avg_retrieval_latency_seconds": sum(latencies) / n,
        },
        "denominators": {"questions": n, "context_chunks": context_total, "relevant_context_chunks": relevant_total},
        "per_question": per_q,
    }


def main():
    questions = [json.loads(l) for l in QUESTIONS.read_text(encoding="utf-8").splitlines() if l.strip()]
    print("Building shared components (single embedding model + optional reranker)...")
    components = build_rag_service(with_llm=False, with_reranker=True, verbose=True)

    configs = {
        "A_baseline_hybrid_top4": {
            "candidate_pool": 4, "rerank": False, "dedup": False, "template_dedup": False,
            "intent_matching": False, "policy_section_bonus": 0.0, "verified_pages": False,
            "currency_norm": False, "context_expansion": False,
            "max_context_chunks": 5, "max_context_tokens": 1500,
        },
        "B1_pool10": {
            "candidate_pool": 10, "rerank": False, "dedup": False, "template_dedup": False,
            "intent_matching": False, "policy_section_bonus": 0.0, "verified_pages": False,
            "currency_norm": False, "context_expansion": False,
            "max_context_chunks": 5, "max_context_tokens": 1500,
        },
        "B2_pool20": {
            "candidate_pool": 20, "rerank": False, "dedup": False, "template_dedup": False,
            "intent_matching": False, "policy_section_bonus": 0.0, "verified_pages": False,
            "currency_norm": False, "context_expansion": False,
            "max_context_chunks": 5, "max_context_tokens": 1500,
        },
        "B3_pool30": {
            "candidate_pool": 30, "rerank": False, "dedup": False, "template_dedup": False,
            "intent_matching": False, "policy_section_bonus": 0.0, "verified_pages": False,
            "currency_norm": False, "context_expansion": False,
            "max_context_chunks": 5, "max_context_tokens": 1500,
        },
        "C_hybrid_rerank": {
            "candidate_pool": 20, "rerank": True, "dedup": False, "template_dedup": False,
            "intent_matching": False, "policy_section_bonus": 0.0, "verified_pages": False,
            "currency_norm": False, "context_expansion": False,
            "max_context_chunks": 5, "max_context_tokens": 1500,
        },
        "D_rerank_dedup": {
            "candidate_pool": 20, "rerank": True, "dedup": True, "template_dedup": True,
            "intent_matching": False, "policy_section_bonus": 0.0, "verified_pages": False,
            "currency_norm": False, "context_expansion": False,
            "max_context_chunks": 5, "max_context_tokens": 1500,
        },
        "E_full_2500": {
            "candidate_pool": 30, "rerank": True, "dedup": True, "template_dedup": True,
            "intent_matching": True, "policy_section_bonus": 0.15, "verified_pages": True,
            "currency_norm": True, "context_expansion": False,
            "max_context_chunks": 6, "max_context_tokens": 2500,
        },
        "E_full_3500_expanded": {
            "candidate_pool": 30, "rerank": True, "dedup": True, "template_dedup": True,
            "intent_matching": True, "policy_section_bonus": 0.15, "verified_pages": True,
            "currency_norm": True, "context_expansion": True,
            "max_context_chunks": 7, "max_context_tokens": 3500,
        },
        "E1_budget1500": {
            "candidate_pool": 30, "rerank": True, "dedup": True, "template_dedup": True,
            "intent_matching": True, "policy_section_bonus": 0.15, "verified_pages": True,
            "currency_norm": True, "context_expansion": False,
            "max_context_chunks": 5, "max_context_tokens": 1500,
        },
        "E2_budget2500": {
            "candidate_pool": 30, "rerank": True, "dedup": True, "template_dedup": True,
            "intent_matching": True, "policy_section_bonus": 0.15, "verified_pages": True,
            "currency_norm": True, "context_expansion": False,
            "max_context_chunks": 6, "max_context_tokens": 2500,
        },
        "E3_budget3500": {
            "candidate_pool": 30, "rerank": True, "dedup": True, "template_dedup": True,
            "intent_matching": True, "policy_section_bonus": 0.15, "verified_pages": True,
            "currency_norm": True, "context_expansion": False,
            "max_context_chunks": 7, "max_context_tokens": 3500,
        },
    }

    results = {}
    for name, cfg in configs.items():
        print(f"\nRunning {name} ...")
        results[name] = run_config(components, questions, cfg)
        m = results[name]["metrics"]
        print(f"  doc_hit={m['document_hit_rate']:.3f} evidence_ctx={m['exact_evidence_context_rate']:.3f} "
              f"mrr={m['mrr']:.3f} page={m['page_match_rate']:.3f} "
              f"coverage={m['context_evidence_coverage']:.3f} dup={m['duplicate_context_ratio']:.3f} "
              f"lat={m['avg_retrieval_latency_seconds']:.3f}s")

    out = {
        "evaluation_type": "retrieval-only (no LLM)",
        "question_count": len(questions),
        "configurations": results,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved to {OUTPUT}")


if __name__ == "__main__":
    main()
