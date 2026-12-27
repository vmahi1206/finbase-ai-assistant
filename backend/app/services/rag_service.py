"""
RAG Service for FinBase Financial Customer Support Assistant

End-to-end RAG pipeline that combines:
1. Financial query analysis
2. Hybrid retrieval (semantic + BM25 + RRF)
3. Evidence selection, deduplication and optional context expansion
4. Structured context construction
5. Grounded answer generation with Gemini LLM
6. Citation validation and financial claim validation
7. Structured AnswerResult assembly

All inter-service calls use the actual signatures and return types of the
underlying services. Designed for Python 3.11 with modular components.
"""

import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add project root to path for imports
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.core.config import config as default_config
from app.schemas.answer_schema import AnswerResult, SourceCitation
from app.services.answer_validator import FinancialAnswerValidator
from app.services.bm25_service import BM25Service
from app.services.citation_validator import CitationValidator
from app.services.clarification_service import ClarificationService
from app.services.context_builder import ContextBuilder
from app.services.context_expander import ContextExpander
from app.services.condition_aware_expander import ConditionAwareEvidenceExpander
from app.services.conversation_memory import ConversationMemory
from app.services.currency_normalizer import normalize_currency_in_context
from app.services.document_loader import DocumentLoader
from app.services.embedding_service import EmbeddingService
from app.services.evidence_selector import EvidenceSelector
from app.services.financial_quality_handler import FinancialQualityHandler
from app.services.financial_query_analyzer import FinancialQueryAnalyzer
from app.services.hybrid_retrieval_service import HybridRetrievalService
from app.services.llm_service import LLMService, LLMServiceError
from app.services.page_metadata_resolver import get_resolver
from app.services.query_rewriter import QueryRewriter
from app.services.result_deduplicator import ResultDeduplicator
from app.services.reranker_service import RerankerService
from app.services.retrieval_service import RetrievalService
from app.services.security_guard import SecurityGuard
from app.services.sensitive_data_handler import SensitiveDataHandler
from app.services.session_manager import SessionManager
from app.services.text_preprocessor import TextPreprocessor
from app.services.topic_tracker import TopicTracker
from app.services.vector_store import VectorStoreService


logger = logging.getLogger(__name__)


class RAGService:
    """
    End-to-end RAG service for FinBase Financial Customer Support Assistant.

    Components are modular and can be replaced individually. Every component is
    optional so the service can be instantiated for retrieval-only debugging or
    for full answer generation.
    """

    def __init__(
        self,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStoreService] = None,
        bm25_service: Optional[BM25Service] = None,
        hybrid_retrieval_service: Optional[HybridRetrievalService] = None,
        document_loader: Optional[DocumentLoader] = None,
        text_preprocessor: Optional[TextPreprocessor] = None,
        reranker_service: Optional[RerankerService] = None,
        llm_service: Optional[LLMService] = None,
        text_preprocessor_service: Optional[TextPreprocessor] = None,
        financial_query_analyzer: Optional[FinancialQueryAnalyzer] = None,
        evidence_selector: Optional[EvidenceSelector] = None,
        context_builder: Optional[ContextBuilder] = None,
        citation_validator: Optional[CitationValidator] = None,
        answer_validator: Optional[FinancialAnswerValidator] = None,
        financial_quality_handler: Optional[FinancialQualityHandler] = None,
        result_deduplicator: Optional[ResultDeduplicator] = None,
        context_expander: Optional[ContextExpander] = None,
        condition_aware_expander: Optional[ConditionAwareEvidenceExpander] = None,
        config: Any = None,
        session_manager: Optional[SessionManager] = None,
        conversation_memory: Optional[ConversationMemory] = None,
        query_rewriter: Optional[QueryRewriter] = None,
        topic_tracker: Optional[TopicTracker] = None,
        clarification_service: Optional[ClarificationService] = None,
        sensitive_data_handler: Optional[SensitiveDataHandler] = None,
        security_guard: Optional[SecurityGuard] = None,
    ):
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_service = bm25_service
        self.hybrid_retrieval_service = hybrid_retrieval_service
        self.reranker_service = reranker_service
        self.document_loader = document_loader
        self.text_preprocessor = text_preprocessor or text_preprocessor_service
        self.text_preprocessor_service = self.text_preprocessor
        self.llm_service = llm_service
        self.financial_query_analyzer = financial_query_analyzer or FinancialQueryAnalyzer()
        self.evidence_selector = evidence_selector or EvidenceSelector()
        self.context_builder = context_builder or ContextBuilder()
        self.citation_validator = citation_validator or CitationValidator()
        self.answer_validator = answer_validator or FinancialAnswerValidator()
        self.financial_quality_handler = financial_quality_handler or FinancialQualityHandler()
        self.result_deduplicator = result_deduplicator or ResultDeduplicator()
        self.context_expander = context_expander
        self.condition_aware_expander = condition_aware_expander or ConditionAwareEvidenceExpander()
        self.config = config if config is not None else default_config
        self._all_chunks_cache: Optional[List[Dict[str, Any]]] = None
        self.session_manager = session_manager or SessionManager(
            timeout_minutes=self.config.session_timeout_minutes,
            max_sessions=self.config.max_active_sessions,
            max_messages_per_session=self.config.max_session_messages,
        )
        self.conversation_memory = conversation_memory or ConversationMemory(
            window_size=self.config.conversation_window_size,
            token_budget=self.config.conversation_token_budget,
            max_messages=self.config.max_session_messages,
        )
        self.query_rewriter = query_rewriter or QueryRewriter(
            self.llm_service,
            enable_llm_fallback=self.config.selective_llm_rewriting_enabled,
        )
        self.topic_tracker = topic_tracker or TopicTracker(self.financial_query_analyzer)
        self.clarification_service = clarification_service or ClarificationService(self.financial_query_analyzer)
        self.sensitive_data_handler = sensitive_data_handler or SensitiveDataHandler()
        self.security_guard = security_guard or SecurityGuard(self.config.max_user_input_length)

        logger.info("RAG service initialized")

    def answer_question(
        self,
        question: str,
        retrieval_mode: str = "hybrid",
        top_k: Optional[int] = None,
        category_filter: Optional[str] = None,
        source_filename_filter: Optional[str] = None,
        content_type_filter: Optional[str] = None,
        similarity_threshold: Optional[float] = None,
        enable_reranking: Optional[bool] = None,
        enable_conversation_memory: Optional[bool] = None,
        context_expansion: bool = False,
        duplicate_suppression: bool = True,
        candidate_top_k: Optional[int] = None,
        enable_verified_pages: bool = True,
        enable_currency_normalization: bool = True,
        policy_section_bonus: Optional[float] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process a customer question through the complete RAG pipeline.

        Returns:
            Dictionary with keys: question, answer (AnswerResult.to_dict()),
            sources, metadata.
        """
        total_start = time.time()
        conversation_enabled = (
            self.config.conversation_memory_enabled
            if enable_conversation_memory is None
            else enable_conversation_memory
        )
        if enable_reranking is None:
            enable_reranking = bool(getattr(self.config, "reranker_enabled", False))

        # Resolve or create only the requested session. An unknown supplied ID
        # is rejected rather than silently creating a different user's session.
        created_session = session_id is None
        if created_session:
            session = self.session_manager.create_session()
        else:
            session = self.session_manager.get_session(session_id)
            if session is None:
                return self._build_error_response(
                    "Unknown or expired session",
                    "This conversation session is unavailable or expired. Start a new session.",
                    "error",
                    original_question=question or "",
                )
        session_id = session.session_id

        if not question or not question.strip():
            return self._build_error_response(
                "Empty question", "Please provide a valid question.", "error",
                original_question=question or "", session_id=session_id,
            )

        original_question = question.strip()
        if len(original_question) > self.config.max_user_input_length:
            return self._build_error_response(
                "Input too long", "Please shorten your question and try again.", "error",
                original_question="[INPUT_REDACTED]", session_id=session_id,
            )

        security = self.security_guard.inspect(original_question)
        if not security["safe"]:
            return self._conversation_early_response(
                session, original_question, self.security_guard.refusal(), "out_of_scope",
                session_id, "security_guard", time.time() - total_start,
            )

        sensitive = self.sensitive_data_handler.inspect_and_redact(original_question)
        sanitized_question = str(sensitive["redacted_text"]) if self.config.sensitive_data_redaction_enabled else original_question
        if sensitive["contains_sensitive_data"] and self.config.sensitive_data_redaction_enabled:
            # The raw secret is never put into session messages, logs or Gemini input.
            return self._conversation_early_response(
                session, sanitized_question, self.sensitive_data_handler.safe_notice(), "out_of_scope",
                session_id, "sensitive_data_redaction", time.time() - total_start,
            )

        scope_message = self.security_guard.scope_limitation(sanitized_question)
        if scope_message:
            return self._conversation_early_response(
                session, sanitized_question, scope_message, "out_of_scope", session_id,
                "financial_scope_guard", time.time() - total_start,
            )

        normalized_question = sanitized_question.strip()

        # Use only recent sanitized conversation for reference resolution.
        history = self.conversation_memory.history_for_prompt(session) if conversation_enabled else []
        topic = self.topic_tracker.analyze(normalized_question, session)
        if topic.get("topic_changed"):
            session.pending_clarification = None
        self.topic_tracker.update(session, topic)

        rewrite_start = time.perf_counter()
        rewrite_result = (
            self.query_rewriter.rewrite(normalized_question, history, session)
            if self.config.query_rewriting_enabled and conversation_enabled
            else {
                "original_question": normalized_question,
                "rewritten_question": normalized_question,
                "rewrite_required": False,
                "rewrite_method": "disabled_or_no_memory",
                "resolved_entities": {},
                "clarification_required": False,
                "clarification_question": None,
                "rewrite_latency": 0.0,
            }
        )
        rewritten_question = rewrite_result["rewritten_question"]
        rewrite_latency = time.perf_counter() - rewrite_start
        if rewrite_result.get("clarification_required"):
            session.pending_clarification = {
                "kind": "unresolved_reference",
                "original_question": normalized_question,
                "clarification_question": rewrite_result["clarification_question"],
            }
            return self._conversation_early_response(
                session, normalized_question, rewrite_result["clarification_question"],
                "needs_clarification", session_id, rewrite_result.get("rewrite_method", "clarification"),
                time.time() - total_start, original_question=original_question,
                rewritten_question=rewritten_question, rewrite_latency=rewrite_latency,
            )

        # Ask only when a singular fee query lacks the required card variant.
        missing = self.clarification_service.identify_missing(rewritten_question, topic["analysis"])
        if missing:
            self.clarification_service.begin(session, missing)
            return self._conversation_early_response(
                session, normalized_question, missing["clarification_question"],
                "needs_clarification", session_id, "missing_product_variant",
                time.time() - total_start, original_question=original_question,
                rewritten_question=rewritten_question, rewrite_latency=rewrite_latency,
            )

        # Step 2: Financial query analysis
        query_analysis_start = time.time()
        query_analysis = self.financial_query_analyzer.analyze(rewritten_question)
        query_analysis_latency = time.time() - query_analysis_start
        logger.info(
            "Question analysis: %s",
            {
                k: query_analysis.get(k)
                for k in ("categories", "products", "amounts", "time_periods")
            },
        )

        # Step 3: Retrieve relevant chunks (HybridRetrievalService.retrieve uses `query`)
        retrieval_start = time.time()
        if self.hybrid_retrieval_service is None:
            return self._build_error_response(
                "Retrieval service unavailable",
                "Hybrid retrieval service is not configured.",
                "error",
                original_question=normalized_question,
            )
        effective_k = (
            candidate_top_k
            if candidate_top_k is not None
            else (
                top_k if top_k is not None
                else getattr(self.config, "retrieval_candidate_pool_size", self.config.retrieval_top_k)
            )
        )
        retrieval_response = self.hybrid_retrieval_service.retrieve(
            query=rewritten_question,
            top_k=effective_k,
            category_filter=category_filter,
            source_filename_filter=source_filename_filter,
            content_type_filter=content_type_filter,
            similarity_threshold=similarity_threshold,
            enable_threshold_filter=similarity_threshold is not None,
        )
        # HybridRetrievalResponse.results is a list of HybridRetrievalResult objects
        retrieved_chunks = [r.to_dict() for r in retrieval_response.results]
        if enable_verified_pages or enable_currency_normalization:
            resolver = get_resolver() if enable_verified_pages else None
            enriched = []
            for chunk in retrieved_chunks:
                c = resolver.apply(chunk) if resolver else dict(chunk)
                if enable_currency_normalization:
                    c["text"] = normalize_currency_in_context(c.get("text", ""))
                enriched.append(c)
            retrieved_chunks = enriched
        retrieval_latency = time.time() - retrieval_start
        logger.info("Retrieved %d chunks in %.3fs", len(retrieved_chunks), retrieval_latency)

        # Optional reranking (cross-encoder loaded once via factory)
        rerank_latency = 0.0
        if enable_reranking and self.reranker_service and retrieved_chunks:
            rerank_start = time.time()
            retrieved_chunks = self.reranker_service.rerank_results(
                rewritten_question, retrieved_chunks, top_k=min(len(retrieved_chunks), effective_k)
            )
            rerank_latency = time.time() - rerank_start

        # Step 4: Evidence selection
        evidence_start = time.time()
        selector = self.evidence_selector
        if policy_section_bonus is not None and hasattr(selector, "policy_section_bonus"):
            original_bonus = selector.policy_section_bonus
            selector.policy_section_bonus = policy_section_bonus
        else:
            original_bonus = None
        try:
            selected_chunks = selector.select_evidence_for_question(
                rewritten_question,
                retrieved_chunks,
                query_analysis=query_analysis,
            )
        finally:
            if original_bonus is not None:
                selector.policy_section_bonus = original_bonus
        evidence_latency = time.time() - evidence_start

        # Step 5: Deduplication (returns tuple: list, stats)
        dedup_start = time.time()
        if duplicate_suppression:
            deduped_chunks, dedup_stats = self.result_deduplicator.deduplicate(selected_chunks)
        else:
            deduped_chunks, dedup_stats = selected_chunks, {"duplicates_removed": 0}
        dedup_latency = time.time() - dedup_start

        # Step 6: Context expansion (optional; returns list of dicts)
        expansion_latency = 0.0
        expanded_chunks = deduped_chunks
        condition_expansion_latency = 0.0
        condition_companions: List[Dict[str, Any]] = []
        condition_dedup_stats: Dict[str, Any] = {"duplicates_removed": 0}
        if (
            getattr(self.config, "condition_aware_context_enabled", True)
            and self.condition_aware_expander
            and deduped_chunks
            and self.context_builder.max_context_chunks > 1
        ):
            condition_start = time.perf_counter()
            all_chunks = self._get_all_chunks()
            if enable_verified_pages:
                resolver = get_resolver()
                all_chunks = [resolver.apply(chunk) for chunk in all_chunks]
            condition_companions = self.condition_aware_expander.select(
                rewritten_question, deduped_chunks, all_chunks
            )
            if condition_companions:
                reserve = min(len(condition_companions), self.context_builder.max_context_chunks - 1)
                with_companions = deduped_chunks[: self.context_builder.max_context_chunks - reserve] + condition_companions[:reserve]
                expanded_chunks, condition_dedup_stats = self.result_deduplicator.deduplicate(with_companions)
            condition_expansion_latency = time.perf_counter() - condition_start
        if context_expansion and self.context_expander:
            expansion_start = time.time()
            expanded_chunks = self.context_expander.expand(
                deduped_chunks,
                self._get_all_chunks(),
            )
            expansion_latency = time.time() - expansion_start

        # Step 7: Build structured context
        context_start = time.time()
        context_result = self.context_builder.build_context(
            expanded_chunks,
            question=rewritten_question,
        )
        context_latency = time.time() - context_start
        context_text = context_result.get("context_text", "")
        context_chunks = context_result.get("context_chunks", [])
        source_mapping = context_result.get("source_mapping", {})

        # Step 8: Generate answer with LLM
        llm_start = time.time()
        token_usage: Optional[Dict[str, Any]] = None
        llm_error: Optional[str] = None
        llm_response: Dict[str, Any] = {}
        if self.llm_service is None:
            llm_error = "LLM service is not configured."
        elif not context_text:
            llm_error = "No retrieved policy evidence available to answer the question."
        else:
            try:
                llm_response = self.llm_service.generate_grounded_answer(
                    question=rewritten_question,
                    context_text=context_text,
                    conversation_history=(
                        self.context_builder.build_conversation_history(
                            history, self.config.conversation_token_budget
                        )["history_text"]
                        if history else None
                    ),
                    original_question=original_question,
                )
                token_usage = llm_response.get("token_usage")
            except LLMServiceError as e:
                llm_error = str(e)
                logger.error("LLM generation failed: %s", e)
            except Exception as e:
                llm_error = f"LLM generation failed: {e}"
                logger.exception("Unexpected LLM generation error")
        llm_latency = time.time() - llm_start
        answer_text = llm_response.get("answer") if llm_error is None else ""
        generated_sensitive = self.sensitive_data_handler.inspect_and_redact(answer_text or "")
        if generated_sensitive["contains_sensitive_data"]:
            # Never persist or return credential-like values even if a model echoed them.
            answer_text = str(generated_sensitive["redacted_text"])
            llm_response["answer"] = answer_text

        # Build source-indexed chunks for citation validation (S1, S2, ...)
        citation_chunks: List[Dict[str, Any]] = []
        for source_id, meta in source_mapping.items():
            chunk_copy = dict(meta)
            chunk_copy["chunk_id"] = source_id
            citation_chunks.append(chunk_copy)

        # Step 9: Validate citations
        citation_start = time.time()
        citation_validation = self.citation_validator.validate_citations(
            answer_text=answer_text,
            available_chunks=citation_chunks,
        )
        citation_latency = time.time() - citation_start

        # Step 10: Validate financial claims
        answer_validation_start = time.time()
        answer_validation = self.answer_validator.validate_answer(
            question=rewritten_question,
            answer=answer_text,
            retrieved_context=context_text,
            citations=citation_validation.get("citations_found", []),
        )
        answer_validation_latency = time.time() - answer_validation_start

        # Build source citations from source_mapping (only cited sources, if any)
        cited_source_ids = {
            c["source_id"] for c in citation_validation.get("citations_found", [])
            if isinstance(c, dict) and "source_id" in c
        }
        sources: List[Dict[str, Any]] = []
        source_citations: List[SourceCitation] = []
        for idx, (source_id, meta) in enumerate(source_mapping.items()):
            raw_pages = meta.get("source_pages", [])
            if isinstance(raw_pages, str):
                raw_pages = re.findall(r"\d+", raw_pages)
            normalized_pages = [int(p) for p in (raw_pages or []) if str(p).isdigit()]
            raw_verified_pages = meta.get("verified_source_pages") or []
            if isinstance(raw_verified_pages, str):
                raw_verified_pages = re.findall(r"\d+", raw_verified_pages)
            verified_pages = [int(p) for p in raw_verified_pages if str(p).isdigit()]
            source_entry = {
                "source_id": source_id,
                "chunk_id": meta.get("chunk_id", ""),
                "source_filename": meta.get("source_filename", ""),
                "document_title": meta.get("document_title", ""),
                "document_code": meta.get("document_code", ""),
                "category": meta.get("category", ""),
                "page_start": meta.get("page_start"),
                "page_end": meta.get("page_end"),
                "source_pages": normalized_pages,
                "page_verified": bool(verified_pages),
                "verified_source_pages": verified_pages,
                "section_number": meta.get("section_number"),
                "section_title": meta.get("section_title"),
                "content_type": meta.get("content_type", ""),
                "similarity_score": meta.get("similarity_score"),
                "semantic_score": meta.get("semantic_score"),
                "rrf_score": context_chunks[idx].get("rrf_score") if idx < len(context_chunks) else None,
                "text": context_chunks[idx].get("text", "") if idx < len(context_chunks) else "",
            }
            sources.append(source_entry)
            if not cited_source_ids or source_id in cited_source_ids:
                source_citations.append(
                    SourceCitation(
                        source_id=source_id,
                        source_filename=source_entry["source_filename"] or "",
                        document_title=source_entry["document_title"] or "",
                        document_code=source_entry["document_code"] or "",
                        category=source_entry["category"] or "",
                        page_start=verified_pages[0] if verified_pages else None,
                        page_end=verified_pages[-1] if verified_pages else None,
                        source_pages=verified_pages,
                        section_number=source_entry["section_number"],
                        section_title=source_entry["section_title"],
                        supporting_claim=source_entry["text"][:300],
                    )
                )

        # Determine answer status from actual validation signals
        status = self._determine_status(
            answer_text=answer_text,
            llm_error=llm_error,
            context_text=context_text,
            citation_validation=citation_validation,
            answer_validation=answer_validation,
        )
        limitations: List[str] = []
        if citation_validation.get("invalid_citations"):
            limitations.append("Some citations could not be verified against retrieved evidence.")
        if answer_validation.get("unvalidated_claims"):
            limitations.append("Some financial claims could not be verified against retrieved context.")
        for condition in answer_validation.get("missing_conditions", []):
            if condition.get("type") == "missing_material_condition":
                limitations.append("A relevant policy restriction or boundary may be missing; review the cited source before relying on this summary.")
                break
        if answer_validation.get("validation_issues"):
            limitations.extend(str(i) for i in answer_validation["validation_issues"][:3])

        total_latency = time.time() - total_start

        answer_result = AnswerResult(
            question=original_question,
            status=status,
            answer=answer_text,
            citations=source_citations,
            clarification_question=llm_response.get("clarification_question"),
            limitations=limitations,
            retrieved_chunks_count=len(retrieved_chunks),
            context_chunks_count=len(context_chunks),
            retrieval_latency_seconds=retrieval_latency,
            llm_latency_seconds=llm_latency,
            total_latency_seconds=total_latency,
            token_usage=token_usage,
            retrieval_mode=retrieval_mode,
        )

        user_message = self.conversation_memory.message(
            role="user",
            session_id=session_id,
            content=normalized_question,
            original_question=normalized_question,
            rewritten_question=rewritten_question,
        )
        assistant_message = self.conversation_memory.message(
            role="assistant",
            session_id=session_id,
            content=answer_text,
            answer_status=status,
            citations=[c.model_dump() for c in source_citations],
            original_question=normalized_question,
            rewritten_question=rewritten_question,
        )
        if conversation_enabled:
            self.conversation_memory.add(session, user_message)
            self.conversation_memory.add(session, assistant_message)
        self.session_manager.update_session(session)

        return {
            "session_id": session_id,
            "message_id": assistant_message.message_id,
            "original_question": original_question,
            "rewritten_question": rewritten_question,
            "question": original_question,
            "answer": answer_result.model_dump(),
            "sources": sources,
            "clarification_question": answer_result.clarification_question,
            "limitations": limitations,
            "active_category": session.active_category,
            "retrieval_mode": retrieval_mode,
            "rewrite_method": rewrite_result.get("rewrite_method", "none"),
            "rewrite_latency": rewrite_latency,
            "retrieval_latency": retrieval_latency,
            "llm_latency": llm_latency,
            "validation_latency": citation_latency + answer_validation_latency,
            "total_latency": total_latency,
            "token_usage": token_usage,
            "metadata": {
                "query_analysis": query_analysis,
                "retrieval_metadata": {
                    "query_embedding_latency": retrieval_response.query_embedding_latency,
                    "bm25_latency": retrieval_response.bm25_latency,
                    "rrf_fusion_latency": retrieval_response.rrf_fusion_latency,
                    "total_chunks_retrieved": len(retrieved_chunks),
                    "chunks_after_evidence_selection": len(selected_chunks),
                    "chunks_after_dedup": len(deduped_chunks),
                    "chunks_after_expansion": len(expanded_chunks),
                    "chunks_used_in_context": len(context_chunks),
                    "context_token_count_estimated": context_result.get("token_count", 0),
                    "dedup_stats": dedup_stats,
                },
                "timing": {
                    "rewrite_latency": rewrite_latency,
                    "query_analysis_latency": query_analysis_latency,
                    "retrieval_latency": retrieval_latency,
                    "reranking_latency": rerank_latency,
                    "evidence_selection_latency": evidence_latency,
                    "dedup_latency": dedup_latency,
                    "context_expansion_latency": expansion_latency,
                    "condition_expansion_latency": condition_expansion_latency,
                    "condition_companions_added": len(condition_companions),
                    "condition_duplicate_context_removed": condition_dedup_stats.get("duplicates_removed", 0),
                    "context_building_latency": context_latency,
                    "llm_latency": llm_latency,
                    "citation_validation_latency": citation_latency,
                    "answer_validation_latency": answer_validation_latency,
                    "total_latency": total_latency,
                },
                "validation": {
                    "citation_validation": citation_validation,
                    "answer_validation": answer_validation,
                },
                "error": llm_error,
                "config": {
                    "retrieval_mode": retrieval_mode,
                    "top_k": top_k if top_k is not None else self.config.retrieval_top_k,
                    "enable_reranking": enable_reranking,
                    "context_expansion": context_expansion,
                    "condition_aware_context": bool(getattr(self.config, "condition_aware_context_enabled", True)),
                    "duplicate_suppression": duplicate_suppression,
                    "candidate_top_k": effective_k,
                    "final_context_chunks": self.context_builder.max_context_chunks,
                    "context_token_budget": self.context_builder.max_context_tokens,
                    "enable_verified_pages": enable_verified_pages,
                    "enable_currency_normalization": enable_currency_normalization,
                    "policy_section_bonus": (
                        policy_section_bonus
                        if policy_section_bonus is not None
                        else getattr(self.evidence_selector, "policy_section_bonus", 0.0)
                    ),
                    "conversation_memory_enabled": conversation_enabled,
                    "conversation_token_budget": self.config.conversation_token_budget,
                },
            },
        }

    @staticmethod
    def _determine_status(
        answer_text: str,
        llm_error: Optional[str],
        context_text: str,
        citation_validation: Dict[str, Any],
        answer_validation: Dict[str, Any],
    ) -> str:
        """Map validation signals to the supported AnswerResult status values."""
        if llm_error:
            return "error"
        if not context_text or not answer_text or not answer_text.strip():
            return "insufficient_evidence"

        abstention_patterns = [
            r"(?:not|no)\s+(?:available|provided|mentioned|found|present)\s+in\s+the\s+(?:provided|given|retrieved|knowledge|context|documents?)",
            r"(?:information|details|data)\s+(?:regarding|about|on)\b.*\bis\s+unavailable",
            r"cannot\s+answer\s+(?:from|based\s+on)\s+the\s+(?:provided|context|documents?)",
            r"no\s+information\s+(?:available|provided|about|regarding)",
            r"(?:information|answer|details)\s+.*\bis\s+unavailable\s+in\s+the\s+(?:context|provided|documents?)",
            r"no\s+mention\s+of\b",
            r"cannot\s+answer\s+this\s+question",
        ]
        answer_lower = answer_text.lower()
        if any(re.search(pattern, answer_lower) for pattern in abstention_patterns):
            return "insufficient_evidence"

        if citation_validation.get("invalid_citations"):
            return "insufficient_evidence"

        if answer_validation.get("unvalidated_claims"):
            return "partially_answered"

        if not answer_validation.get("is_valid", True):
            return "partially_answered"

        return "answered"

    def _get_all_chunks(self) -> List[Dict[str, Any]]:
        """Load all chunk metadata once for optional context expansion."""
        if self._all_chunks_cache is not None:
            return self._all_chunks_cache
        metadata_path = Path("backend/data/embeddings/embedding_metadata.jsonl")
        chunks: List[Dict[str, Any]] = []
        if metadata_path.exists():
            with open(metadata_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        chunks.append(json.loads(line))
        self._all_chunks_cache = chunks
        return chunks

    def _build_error_response(
        self,
        error_type: str,
        message: str,
        status: str = "error",
        original_question: str = "",
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Build an error response matching the standard RAG response schema."""
        answer_result = AnswerResult(
            question=original_question,
            status=status,
            answer=message,
            citations=[],
            clarification_question=None,
            limitations=[],
            retrieved_chunks_count=0,
            context_chunks_count=0,
            retrieval_latency_seconds=0.0,
            llm_latency_seconds=0.0,
            total_latency_seconds=0.0,
            token_usage=None,
            retrieval_mode="error",
        )
        return {
            "session_id": session_id,
            "message_id": None,
            "original_question": original_question,
            "rewritten_question": original_question,
            "question": original_question,
            "answer": answer_result.model_dump(),
            "sources": [],
            "metadata": {
                "error": error_type,
                "message": message,
                "timing": {},
                "validation": {},
            },
        }

    def _conversation_early_response(
        self,
        session,
        sanitized_question: str,
        message: str,
        status: str,
        session_id: str,
        rewrite_method: str,
        total_latency: float,
        original_question: Optional[str] = None,
        rewritten_question: Optional[str] = None,
        rewrite_latency: float = 0.0,
    ) -> Dict[str, Any]:
        """Return a safe clarification/refusal without making a Gemini request."""
        original = original_question or sanitized_question
        rewritten = rewritten_question or sanitized_question
        user_message = self.conversation_memory.message(
            role="user", session_id=session_id, content=sanitized_question,
            original_question=sanitized_question, rewritten_question=rewritten,
        )
        assistant_message = self.conversation_memory.message(
            role="assistant", session_id=session_id, content=message,
            answer_status=status, original_question=sanitized_question,
            rewritten_question=rewritten,
        )
        if self.config.conversation_memory_enabled:
            self.conversation_memory.add(session, user_message)
            self.conversation_memory.add(session, assistant_message)
        self.session_manager.update_session(session)
        result = AnswerResult(
            question=original,
            status=status,
            answer=message,
            citations=[],
            clarification_question=message if status == "needs_clarification" else None,
            limitations=[],
            retrieved_chunks_count=0,
            context_chunks_count=0,
            total_latency_seconds=total_latency,
            retrieval_mode="hybrid",
        )
        return {
            "session_id": session_id,
            "message_id": assistant_message.message_id,
            "original_question": original,
            "rewritten_question": rewritten,
            "question": original,
            "answer": result.model_dump(),
            "sources": [],
            "clarification_question": result.clarification_question,
            "limitations": [],
            "active_category": session.active_category,
            "retrieval_mode": "hybrid",
            "rewrite_method": rewrite_method,
            "rewrite_latency": rewrite_latency,
            "retrieval_latency": 0.0,
            "llm_latency": 0.0,
            "validation_latency": 0.0,
            "total_latency": total_latency,
            "token_usage": None,
            "metadata": {"safe_early_response": True, "rewrite_method": rewrite_method},
        }

    def get_service_info(self) -> Dict[str, Any]:
        """Get service configuration and status information."""
        info: Dict[str, Any] = {"config": self.config.to_dict()}
        if self.embedding_service:
            info["embedding_service"] = self.embedding_service.get_model_info()
        if self.vector_store:
            info["vector_store"] = self.vector_store.get_collection_info()
        if self.bm25_service:
            info["bm25_service"] = self.bm25_service.get_index_info()
        if self.reranker_service:
            info["reranker_service"] = self.reranker_service.get_model_info()
        if self.llm_service:
            info["llm_service"] = self.llm_service.get_model_info()
        return info


if __name__ == "__main__":
    print("RAG Service module loaded successfully")
    print("Use RAGService with initialized components to process questions")
