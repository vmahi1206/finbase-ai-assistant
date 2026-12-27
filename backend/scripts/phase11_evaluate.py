"""Phase 11 retrieval-only and resumable, quota-aware live evaluation runner."""
import argparse
import hashlib
import json
import math
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.services.rag_service_factory import build_rag_service
from app.services.page_metadata_resolver import get_resolver
from app.services.currency_normalizer import normalize_currency_in_context
from backend.scripts.phase11_scoring import assess_answer, citation_claim_support, requirement_coverage

EVAL = ROOT / "backend" / "evaluation"
DEV = EVAL / "verified_dev_questions.jsonl"
HOLDOUT = EVAL / "heldout_rag_questions.jsonl"
OUT_RETRIEVAL = EVAL / "phase11_retrieval_results.json"
OUT_RAG = EVAL / "phase11_rag_results.json"
MODEL = "gemini-3.5-flash-lite"
REGRESSION_IDS = ["PL_001", "UPI_001", "CC_002", "CC_003", "SA_001", "PL_003", "KYC_002", "KYC_003", "SA_003", "KYC_004", "FD_006", "KYC_005"]
KS = [1, 3, 5, 10]


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def source_text(chunk):
    return str(chunk.get("text") or chunk.get("original_text") or chunk.get("embedding_text") or "")


def requirements(q):
    return q.get("required_facts", []) + q.get("required_conditions", [])


def relevant(chunk, q):
    if chunk.get("source_filename") != q.get("expected_source_filename") or not q.get("answer_class", "answerable") == "answerable":
        return False
    text = source_text(chunk)
    reqs = requirements(q)
    return any(requirement_coverage([req], text) >= 1.0 for req in reqs) if reqs else False


def setup_chunks(chunks, resolve_pages=True):
    resolver = get_resolver() if resolve_pages else None
    result = []
    for raw in chunks:
        item = dict(raw)
        item["text"] = source_text(item)
        if resolver:
            item = resolver.apply(item)
        item["text"] = normalize_currency_in_context(item.get("text", ""))
        result.append(item)
    return result


def duplicate_ratio(chunks):
    if len(chunks) < 2:
        return 0.0
    dup = 0
    seen = []
    for c in chunks:
        words = set(re.findall(r"[a-z0-9]+", source_text(c).lower()))
        if any(words and len(words & old) / max(1, len(words | old)) >= 0.82 for old in seen):
            dup += 1
        seen.append(words)
    return dup / len(chunks)


def evaluate_retrieval_set(rag, questions, label):
    service = rag["rag_service"]
    all_metadata = setup_chunks(service._get_all_chunks(), resolve_pages=True)
    per = []
    for i, q in enumerate(questions, 1):
        query = q["question"]
        started = time.perf_counter()
        analysis = service.financial_query_analyzer.analyze(query)
        response = service.hybrid_retrieval_service.retrieve(query=query, top_k=30, enable_threshold_filter=False)
        candidates = setup_chunks([x.to_dict() for x in response.results], resolve_pages=True)
        rerank_start = time.perf_counter()
        reranked = service.reranker_service.rerank_results(query, candidates, top_k=len(candidates)) if service.reranker_service and candidates else candidates
        rerank_latency = time.perf_counter() - rerank_start
        selected = service.evidence_selector.select_evidence_for_question(query, reranked, query_analysis=analysis)
        deduped, dedup_stats = service.result_deduplicator.deduplicate(selected)
        base_context = service.context_builder.build_context(deduped, question=query)

        companion_start = time.perf_counter()
        companions = service.condition_aware_expander.select(query, deduped, all_metadata)
        max_chunks = service.context_builder.max_context_chunks
        reserve = min(len(companions), max(0, max_chunks - 1))
        enhanced_chunks = (deduped[: max(1, max_chunks - reserve)] + companions[:reserve]) if companions and reserve else deduped
        if companions and reserve:
            enhanced_chunks, _ = service.result_deduplicator.deduplicate(enhanced_chunks)
        enhanced_context = service.context_builder.build_context(enhanced_chunks, question=query)
        condition_latency = time.perf_counter() - companion_start
        end_to_end = time.perf_counter() - started

        relevant_ids = {c.get("chunk_id") for c in all_metadata if relevant(c, q)}
        ranked = reranked[:10]
        rows = {}
        for name, context in (("e1", base_context), ("condition_aware", enhanced_context)):
            relevant_ranks = [idx + 1 for idx, chunk in enumerate(ranked) if chunk.get("chunk_id") in relevant_ids]
            exact_evidence_ranks = [idx + 1 for idx, chunk in enumerate(ranked) if relevant(chunk, q)]
            final_chunks = context.get("context_chunks", [])
            final_rel = [c for c in final_chunks if c.get("chunk_id") in relevant_ids]
            facts_context = requirement_coverage(requirements(q), "\n".join(source_text(c) for c in final_chunks)) if q.get("answer_class", "answerable") == "answerable" else None
            verified_rel = [c for c in final_rel if c.get("page_verified") is True]
            correct_verified = [c for c in verified_rel if set(c.get("source_pages") or []) & set(q.get("expected_source_pages") or [])]
            rows[name] = {
                "document_hit_at_k": {str(k): any(c.get("source_filename") == q.get("expected_source_filename") for c in ranked[:k]) for k in KS} if q.get("expected_source_filename") else {},
                "evidence_hit_at_k": {str(k): any(c.get("chunk_id") in relevant_ids for c in ranked[:k]) for k in KS},
                "evidence_recall_at_k": {str(k): (sum(c.get("chunk_id") in relevant_ids for c in ranked[:k]) / len(relevant_ids) if relevant_ids else None) for k in KS},
                "mrr": 1 / relevant_ranks[0] if relevant_ranks else 0.0,
                "first_supporting_evidence_rank": relevant_ranks[0] if relevant_ranks else None,
                "final_context_requirement_coverage": facts_context,
                "final_context_chunk_ids": [c.get("chunk_id") for c in final_chunks],
                "final_context_source_pages": [{"chunk_id": c.get("chunk_id"), "pages": c.get("source_pages", []), "page_verified": c.get("page_verified") is True} for c in final_chunks],
                "page_match_in_context": any(set(c.get("source_pages") or []) & set(q.get("expected_source_pages") or []) for c in verified_rel),
                "verified_support_page_accuracy": (len(correct_verified) / len(verified_rel)) if verified_rel else None,
                "verified_support_page_count": len(verified_rel),
                "relevant_chunks_in_top10": len(relevant_ranks),
                "relevant_chunk_denominator": len(relevant_ids),
                "duplicate_context_ratio": duplicate_ratio(final_chunks),
                "context_tokens_estimated": context.get("token_count", 0),
            }
        per.append({
            "question_id": q["question_id"], "question": query, "category": q.get("category"), "answer_class": q.get("answer_class", "answerable"),
            "expected_source_filename": q.get("expected_source_filename"), "expected_source_pages": q.get("expected_source_pages", []),
            "top10": [{"rank": rank, "chunk_id": c.get("chunk_id"), "source_filename": c.get("source_filename"), "page_start": c.get("page_start"), "page_verified": c.get("page_verified") is True, "section": c.get("section_title"), "content_type": c.get("content_type"), "relevant": c.get("chunk_id") in relevant_ids, "excerpt": source_text(c)[:220]} for rank, c in enumerate(ranked, 1)],
            "e1": rows["e1"], "condition_aware": rows["condition_aware"],
            "timing_seconds": {"query_embedding": response.query_embedding_latency, "bm25": response.bm25_latency, "rrf_fusion": response.rrf_fusion_latency, "retrieval_total": response.total_latency, "reranking": rerank_latency, "condition_expansion": condition_latency, "pipeline_total": end_to_end},
            "candidate_count": len(candidates), "selected_count": len(selected), "deduped_count": len(deduped), "duplicates_removed": dedup_stats.get("duplicates_removed", 0), "condition_companion_count": len(companions),
        })
        print(f"[{label} {i}/{len(questions)}] {q['question_id']} evidence@5={rows['e1']['evidence_hit_at_k']['5']} -> {rows['condition_aware']['evidence_hit_at_k']['5']} companion={len(companions)}", flush=True)
    aggregates = {name: aggregate_retrieval(per, name) for name in ("e1", "condition_aware")}
    return {"label": label, "question_count": len(questions), "retrieval_config": {"baseline": "E1 (candidate pool 30, rerank, FAQ dedup, intent matching, bonus .15, verified pages, currency norm, 5 chunks, 1500 token budget)", "improved": "E1 + one same-document condition companion; same E1 settings"}, "metrics": aggregates, "per_question_results": per}


def percentile(values, pct):
    values = sorted(values)
    if not values:
        return None
    return values[max(0, math.ceil(pct * len(values)) - 1)]


def aggregate_retrieval(rows, variant):
    ans = [r for r in rows if r.get("answer_class") == "answerable"]
    metrics = {}
    for k in KS:
        docs = [r[variant]["document_hit_at_k"].get(str(k)) for r in ans]
        evidence = [r[variant]["evidence_hit_at_k"][str(k)] for r in ans]
        recalls = [r[variant]["evidence_recall_at_k"][str(k)] for r in ans if r[variant]["evidence_recall_at_k"][str(k)] is not None]
        metrics[f"document_hit_at_{k}"] = {"numerator": sum(bool(x) for x in docs), "denominator": len(docs), "rate": sum(bool(x) for x in docs) / len(docs) if docs else None}
        metrics[f"supporting_evidence_hit_at_{k}"] = {"numerator": sum(bool(x) for x in evidence), "denominator": len(evidence), "rate": sum(bool(x) for x in evidence) / len(evidence) if evidence else None}
        metrics[f"evidence_recall_at_{k}"] = {"mean": statistics.mean(recalls) if recalls else None, "question_denominator": len(recalls)}
    vals = [r[variant]["mrr"] for r in ans]
    cover = [r[variant]["final_context_requirement_coverage"] for r in ans if r[variant]["final_context_requirement_coverage"] is not None]
    pages = [r[variant]["verified_support_page_accuracy"] for r in ans if r[variant]["verified_support_page_accuracy"] is not None]
    dup = [r[variant]["duplicate_context_ratio"] for r in ans]
    lat = [r["timing_seconds"]["retrieval_total"] + r["timing_seconds"]["reranking"] for r in rows]
    metrics.update({"mrr": statistics.mean(vals) if vals else None, "final_context_support_coverage_mean": statistics.mean(cover) if cover else None, "verified_page_accuracy": statistics.mean(pages) if pages else None, "verified_page_accuracy_denominator": len(pages), "duplicate_context_ratio_mean": statistics.mean(dup) if dup else None, "retrieval_latency_seconds": {"mean": statistics.mean(lat) if lat else None, "median": statistics.median(lat) if lat else None, "p95": percentile(lat, .95), "n": len(lat)}})
    return metrics


def load_existing_rag_results():
    if OUT_RAG.exists():
        return json.loads(OUT_RAG.read_text(encoding="utf-8"))
    return {"model": MODEL, "evaluation_date_utc": datetime.now(timezone.utc).isoformat(), "retrieval_config": None, "live_counts": {"dev_attempted": 0, "dev_completed": 0, "heldout_attempted": 0, "heldout_completed": 0}, "development_targeted": [], "heldout": []}


def save_rag_results(data):
    tmp = OUT_RAG.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(OUT_RAG)


def live_run(mode, delay, force_question_id=None):
    data = load_existing_rag_results()
    data["model"] = MODEL
    data["retrieval_config"] = {"candidate_top_k": 30, "reranker": True, "faq_template_dedup": True, "financial_intent_matching": True, "policy_section_bonus": .15, "verified_page_lookup": True, "currency_normalization": True, "final_chunks": 5, "context_budget_estimate": 1500, "condition_aware_companions_max": 4}
    dev = {q["question_id"]: q for q in read_jsonl(DEV)}
    qlist = ([dev[force_question_id]] if force_question_id else [dev[qid] for qid in REGRESSION_IDS]) if mode == "live-dev" else read_jsonl(HOLDOUT)
    field = "development_targeted" if mode == "live-dev" else "heldout"
    done = {r["question_id"] for r in data[field]}
    if not force_question_id:
        qlist = [q for q in qlist if q["question_id"] not in done]
    if not qlist:
        print(f"{mode}: all selected rows already recorded; no Gemini calls made")
        return
    comp = build_rag_service(with_llm=True, with_reranker=True, max_context_chunks=5, max_context_tokens=1500, policy_section_bonus=.15, verbose=True)
    if not comp.get("llm_service"):
        raise RuntimeError("Configured Gemini model service did not initialize")
    data["model"] = comp["llm_service"].model_name
    for i, q in enumerate(qlist, 1):
        if delay and i > 1:
            time.sleep(delay)
        response = comp["rag_service"].answer_question(
            q["question"], retrieval_mode="hybrid", top_k=4, candidate_top_k=30,
            enable_reranking=True, enable_verified_pages=True, enable_currency_normalization=True,
            policy_section_bonus=.15,
        )
        ans = response.get("answer", {})
        metadata = response.get("metadata", {})
        sources = response.get("sources", [])
        cited_ids = {c.get("source_id") for c in ans.get("citations", [])}
        source_by_id = {s.get("source_id"): s for s in sources}
        cited_text = "\n".join(str(source_by_id.get(sid, {}).get("text", "")) for sid in cited_ids)
        all_context = "\n".join(str(s.get("text", "")) for s in sources)
        score = assess_answer(q, ans.get("answer", ""), ans.get("status", "error"))
        expected_reqs = requirements(q)
        support = citation_claim_support(expected_reqs, cited_text)
        exact_cites = re.findall(r"\[S(\d+)\]", ans.get("answer", ""))
        citation_valid = bool(exact_cites) and all(f"S{num}" in source_by_id for num in exact_cites)
        record = {
            "question_id": q["question_id"], "question": q["question"], "category": q.get("category"), "answer_class": q.get("answer_class", "answerable"),
            "execution_success": metadata.get("error") is None and ans.get("status") != "error", "answer_status": ans.get("status"),
            "answer": ans.get("answer", ""), "clarification_question": ans.get("clarification_question"), "limitations": ans.get("limitations", []),
            "rewritten_question": response.get("rewritten_question"), "answer_assessment": score,
            "document_hit": any(s.get("source_filename") == q.get("expected_source_filename") for s in sources) if q.get("expected_source_filename") else None,
            "context_requirement_coverage": requirement_coverage(expected_reqs, all_context) if q.get("answer_class", "answerable") == "answerable" else None,
            "citation_id_validity": citation_valid, "citation_claim_support_heuristic": support,
            "citations": [{"source_id": sid, "source_filename": source_by_id.get(sid, {}).get("source_filename"), "document_title": source_by_id.get(sid, {}).get("document_title"), "section": source_by_id.get(sid, {}).get("section_title") or source_by_id.get(sid, {}).get("section_number"), "page_verified": source_by_id.get(sid, {}).get("page_verified") is True, "page_number": (source_by_id.get(sid, {}).get("source_pages") or [None])[0] if source_by_id.get(sid, {}).get("page_verified") is True else None, "excerpt": source_by_id.get(sid, {}).get("text", "")[:350]} for sid in cited_ids if sid in source_by_id],
            "latency_seconds": {k: response.get(k) for k in ("rewrite_latency", "retrieval_latency", "llm_latency", "validation_latency", "total_latency")},
            "retrieval_phase_latency_seconds": metadata.get("timing", {}), "retrieval_details": metadata.get("retrieval_metadata", {}),
            "token_usage_actual": ans.get("token_usage"), "context_token_count_estimated": metadata.get("retrieval_metadata", {}).get("context_token_count_estimated"),
            "model": data["model"], "error_present": bool(metadata.get("error")),
        }
        if force_question_id:
            data[field] = [old for old in data[field] if old.get("question_id") != q["question_id"]]
            record["retry_after_condition_context_adjustment"] = True
            data.setdefault("targeted_retries", []).append({"question_id": q["question_id"], "reason": "Added source-specific companion evidence; prior live answer omitted tax applicability on the post-24-month fee."})
        data[field].append(record)
        data["live_counts"]["dev_attempted" if mode == "live-dev" else "heldout_attempted"] += 1
        if record["execution_success"]:
            data["live_counts"]["dev_completed" if mode == "live-dev" else "heldout_completed"] += 1
        data["last_updated_utc"] = datetime.now(timezone.utc).isoformat()
        save_rag_results(data)
        print(f"[{mode} {i}/{len(qlist)}] {q['question_id']} status={ans.get('status')} correct={score['correct']} latency={record['latency_seconds'].get('total_latency')}s tokens={record['token_usage_actual']}", flush=True)
        err = str(metadata.get("error") or "").lower()
        if any(term in err for term in ("quota", "rate limit", "429", "resource exhausted")):
            data["stopped_reason"] = "Gemini quota/rate limit; no further calls attempted."
            save_rag_results(data)
            break


def recompute_condition_context_from_saved_dev():
    """Keep saved E1 retrieval ranks; re-run only offline condition selection/context."""
    if not OUT_RETRIEVAL.exists():
        raise RuntimeError("Run retrieval-dev once to create saved E1 candidates first")
    data = json.loads(OUT_RETRIEVAL.read_text(encoding="utf-8"))
    experiment = data["dev_offline_experiment"]
    questions = {q["question_id"]: q for q in read_jsonl(DEV)}
    from app.services.condition_aware_expander import ConditionAwareEvidenceExpander
    from app.services.context_builder import ContextBuilder
    from app.services.page_metadata_resolver import get_resolver
    from app.services.result_deduplicator import ResultDeduplicator
    all_chunks = []
    for line in (ROOT / "backend" / "data" / "embeddings" / "embedding_metadata.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            c["text"] = source_text(c)
            c = get_resolver().apply(c)
            c["text"] = normalize_currency_in_context(c.get("text", ""))
            all_chunks.append(c)
    builder = ContextBuilder(max_context_chunks=5, max_context_tokens=1500)
    expander = ConditionAwareEvidenceExpander()
    deduplicator = ResultDeduplicator(enable_template_dedup=True)
    for row in experiment["per_question_results"]:
        q = questions[row["question_id"]]
        id_map = {c.get("chunk_id"): c for c in all_chunks}
        primary = [id_map[cid] for cid in row["e1"]["final_context_chunk_ids"] if cid in id_map]
        supplements = expander.select(q["question"], primary, all_chunks)
        if supplements and primary:
            reserve = min(len(supplements), 4)
            enhanced_chunks = primary[: min(5 - reserve, len(primary))] + supplements[:reserve]
            enhanced_chunks, _ = deduplicator.deduplicate(enhanced_chunks)
        else:
            enhanced_chunks = primary
        context = builder.build_context(enhanced_chunks, q["question"])
        relevant_ids = {c["chunk_id"] for c in all_chunks if relevant(c, q)}
        rel = [c for c in context["context_chunks"] if c.get("chunk_id") in relevant_ids]
        verified_rel = [c for c in rel if c.get("page_verified") is True]
        correct_pages = [c for c in verified_rel if set(c.get("source_pages") or []) & set(q.get("expected_source_pages") or [])]
        row["condition_aware"] = {
            **row["e1"],
            "final_context_requirement_coverage": requirement_coverage(requirements(q), "\n".join(source_text(c) for c in context["context_chunks"])) if q.get("answer_class", "answerable") == "answerable" else None,
            "final_context_chunk_ids": [c.get("chunk_id") for c in context["context_chunks"]],
            "final_context_source_pages": [{"chunk_id": c.get("chunk_id"), "pages": c.get("source_pages", []), "page_verified": c.get("page_verified") is True} for c in context["context_chunks"]],
            "page_match_in_context": any(set(c.get("source_pages") or []) & set(q.get("expected_source_pages") or []) for c in verified_rel),
            "verified_support_page_accuracy": len(correct_pages) / len(verified_rel) if verified_rel else None,
            "verified_support_page_count": len(verified_rel),
            "duplicate_context_ratio": duplicate_ratio(context["context_chunks"]),
            "context_tokens_estimated": context.get("token_count", 0),
            "condition_companion_count": len(supplements),
        }
    experiment["metrics"]["condition_aware"] = aggregate_retrieval(experiment["per_question_results"], "condition_aware")
    experiment["condition_aware_method"] = "Same saved E1 candidates/ranks; local same-source condition selection recomputed; no embeddings or Gemini calls."
    data["dev_offline_experiment"] = experiment
    data["condition_aware_code_version"] = "2026-12-27 scoped product and hard-restriction prioritization"
    OUT_RETRIEVAL.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(experiment["metrics"], indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["retrieval-dev", "retrieval-heldout", "condition-recompute", "live-dev", "live-heldout"], required=True)
    parser.add_argument("--delay", type=float, default=4.5)
    parser.add_argument("--force-question-id", help="Run exactly one already-evaluated development question as a targeted retry.")
    args = parser.parse_args()
    if args.mode in {"retrieval-dev", "retrieval-heldout"}:
        dataset = DEV if args.mode == "retrieval-dev" else HOLDOUT
        qs = read_jsonl(dataset)
        comp = build_rag_service(with_llm=False, with_reranker=True, max_context_chunks=5, max_context_tokens=1500, policy_section_bonus=.15, verbose=True)
        result = evaluate_retrieval_set(comp, qs, "development" if args.mode == "retrieval-dev" else "heldout")
        existing = json.loads(OUT_RETRIEVAL.read_text(encoding="utf-8")) if OUT_RETRIEVAL.exists() else {}
        existing["evaluation_date_utc"] = datetime.now(timezone.utc).isoformat()
        if args.mode == "retrieval-dev":
            existing["dataset_sha256"] = hashlib.sha256(DEV.read_bytes()).hexdigest()
            existing["dataset_count"] = len(qs)
            existing["dev_offline_experiment"] = result
        else:
            existing["heldout_dataset_sha256"] = hashlib.sha256(HOLDOUT.read_bytes()).hexdigest()
            existing["heldout_offline_experiment"] = result
        existing["model_components"] = {"embedding": comp["embedding_service"].model_name, "reranker": comp["reranker_service"].model_name}
        OUT_RETRIEVAL.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(result["metrics"], indent=2))
    elif args.mode == "condition-recompute":
        recompute_condition_context_from_saved_dev()
    else:
        live_run(args.mode, args.delay, args.force_question_id)


if __name__ == "__main__":
    main()
