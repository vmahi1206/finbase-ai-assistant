"""
Factory for initializing the FinBase RAGService and its dependencies once.

Loads the existing 1,254-document ChromaDB vector store and BM25 metadata
without regenerating embeddings or rebuilding the vector store.
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.core.config import config
from app.services.bm25_service import BM25Service
from app.services.citation_validator import CitationValidator
from app.services.context_builder import ContextBuilder
from app.services.condition_aware_expander import ConditionAwareEvidenceExpander
from app.services.conversation_memory import ConversationMemory
from app.services.embedding_service import EmbeddingService
from app.services.evidence_selector import EvidenceSelector
from app.services.clarification_service import ClarificationService
from app.services.financial_query_analyzer import FinancialQueryAnalyzer
from app.services.hybrid_retrieval_service import HybridRetrievalService
from app.services.llm_service import LLMService
from app.services.query_rewriter import QueryRewriter
from app.services.rag_service import RAGService
from app.services.reranker_service import RerankerService
from app.services.result_deduplicator import ResultDeduplicator
from app.services.security_guard import SecurityGuard
from app.services.sensitive_data_handler import SensitiveDataHandler
from app.services.session_manager import SessionManager
from app.services.topic_tracker import TopicTracker
from app.services.vector_store import VectorStoreService


DEFAULT_EMBEDDINGS_DIR = Path("backend/data/embeddings")
DEFAULT_PERSISTENCE_DIR = Path("backend/vector_store")
DEFAULT_COLLECTION_NAME = "finbase_financial_kb"


def load_bm25_metadata(embeddings_dir: Path = DEFAULT_EMBEDDINGS_DIR):
    """Load existing embedding metadata into BM25Service."""
    bm25_service = BM25Service()
    metadata_path = Path(embeddings_dir) / "embedding_metadata.jsonl"
    ids, docs, metadatas = [], [], []
    with open(metadata_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            m = json.loads(line)
            docs.append(m.get("embedding_text", "") or m.get("original_text", ""))
            ids.append(m.get("chunk_id", ""))
            metadatas.append(m)
    bm25_service.index(ids, docs, metadatas)
    return bm25_service, len(docs)


def build_rag_service(
    persistence_dir: str = str(DEFAULT_PERSISTENCE_DIR),
    collection_name: str = DEFAULT_COLLECTION_NAME,
    embeddings_dir: str = str(DEFAULT_EMBEDDINGS_DIR),
    with_llm: bool = True,
    with_reranker: Optional[bool] = None,
    top_k: Optional[int] = None,
    max_context_chunks: Optional[int] = None,
    max_context_tokens: Optional[int] = None,
    policy_section_bonus: float = 0.15,
    verbose: bool = False,
) -> Dict[str, Any]:
    """Initialize all services once and return a dict with rag_service and components."""
    embedding_service = EmbeddingService()
    embedding_service.load_model()

    vector_store = VectorStoreService(
        persistence_directory=Path(persistence_dir),
        collection_name=collection_name,
    )
    vector_store.initialize()

    bm25_service, bm25_count = load_bm25_metadata(Path(embeddings_dir))

    hybrid_service = HybridRetrievalService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        bm25_service=bm25_service,
        default_top_k=top_k or config.retrieval_top_k,
        enable_threshold=False,
    )

    llm_service = None
    llm_init_error = None
    if with_llm:
        try:
            llm_service = LLMService()
            llm_service.load_model()
        except Exception as e:
            llm_init_error = str(e)

    if with_reranker is None:
        with_reranker = config.reranker_enabled
    reranker_service = None
    if with_reranker:
        reranker_service = RerankerService()
        reranker_service.load_model()

    session_manager = SessionManager(
        timeout_minutes=config.session_timeout_minutes,
        max_sessions=config.max_active_sessions,
        max_messages=config.max_session_messages,
    )
    conversation_memory = ConversationMemory(
        window_size=config.conversation_window_size,
        token_budget=config.conversation_token_budget,
        max_messages=config.max_session_messages,
    )
    financial_query_analyzer = FinancialQueryAnalyzer()

    rag_service = RAGService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        bm25_service=bm25_service,
        hybrid_retrieval_service=hybrid_service,
        reranker_service=reranker_service,
        llm_service=llm_service,
        financial_query_analyzer=financial_query_analyzer,
        evidence_selector=EvidenceSelector(
            policy_section_bonus=policy_section_bonus,
            intent_matching_enabled=True,
        ),
        result_deduplicator=ResultDeduplicator(enable_template_dedup=True),
        context_builder=ContextBuilder(
            max_context_chunks=max_context_chunks or config.max_context_chunks,
            max_context_tokens=max_context_tokens or config.max_context_tokens,
        ),
        condition_aware_expander=ConditionAwareEvidenceExpander(),
        citation_validator=CitationValidator(),
        session_manager=session_manager,
        conversation_memory=conversation_memory,
        query_rewriter=QueryRewriter(
            llm_service,
            enable_llm_fallback=config.selective_llm_rewriting_enabled,
        ),
        topic_tracker=TopicTracker(financial_query_analyzer),
        clarification_service=ClarificationService(financial_query_analyzer),
        sensitive_data_handler=SensitiveDataHandler(),
        security_guard=SecurityGuard(config.max_user_input_length),
        config=config,
    )

    if verbose:
        print(f"  Embedding model: {embedding_service.get_model_info().get('model_name')}")
        print(f"  ChromaDB vectors: {vector_store.get_collection_info().get('count')}")
        print(f"  BM25 documents: {bm25_count}")
        print(f"  LLM model: {llm_service.model_name if llm_service else 'NOT LOADED'}")
        print(f"  Reranker: {reranker_service.model_name if reranker_service else 'disabled'}")
        if llm_init_error:
            print(f"  LLM init error: {llm_init_error}")

    return {
        "rag_service": rag_service,
        "embedding_service": embedding_service,
        "vector_store": vector_store,
        "bm25_service": bm25_service,
        "hybrid_service": hybrid_service,
        "llm_service": llm_service,
        "reranker_service": reranker_service,
        "session_manager": session_manager,
        "conversation_memory": conversation_memory,
        "llm_init_error": llm_init_error,
        "bm25_count": bm25_count,
    }
