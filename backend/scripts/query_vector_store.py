"""
Interactive Terminal Demo for FinBase Customer Support Assistant

Supports interactive chat mode and single-question mode.
Supports multiple retrieval modes: semantic, bm25, hybrid, hybrid_reranked, hybrid_reranked_expanded.

Usage:
    Interactive mode: python backend/scripts/query_vector_store.py
    Single question: python backend/scripts/query_vector_store.py --question "..." --mode hybrid

Features:
- Interactive chat with conversation memory
- Source citations with page numbers and sections
- Quality flags and financial data quality warnings
- Debug mode showing retrieval details
- Session management (new, clear, history)
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add project root to path
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStoreService
from app.services.bm25_service import BM25Service
from app.services.hybrid_retrieval_service import HybridRetrievalService
from app.services.reranker_service import RerankerService
from app.core.config import config
from app.services.document_loader import DocumentLoader
from app.services.text_preprocessor import TextPreprocessor
from app.services.financial_query_analyzer import FinancialQueryAnalyzer
from app.services.evidence_selector import EvidenceSelector
from app.services.context_builder import ContextBuilder
from app.services.citation_validator import CitationValidator
from app.services.answer_validator import FinancialAnswerValidator
from app.services.financial_quality_handler import FinancialQualityHandler
from app.services.result_deduplicator import ResultDeduplicator
from app.services.context_expander import ContextExpander
from app.services.rag_service import RAGService


# Default paths
DEFAULT_PERSISTENCE_DIR = Path("backend/vector_store")
DEFAULT_COLLECTION_NAME = "finbase_financial_kb"
DEFAULT_EMBEDDINGS_DIR = Path("backend/data/embeddings")


def initialize_services():
    """Initialize all services for the demo."""
    print("Initializing FinBase Customer Support Assistant...")

    # Embedding service
    embedding_service = EmbeddingService()
    embedding_service.load_model()
    print("  Embedding service loaded")

    # Vector store
    vector_store = VectorStoreService(
        persistence_directory=DEFAULT_PERSISTENCE_DIR,
        collection_name=DEFAULT_COLLECTION_NAME,
    )
    vector_store.initialize()
    print(f"Vector store loaded: {vector_store.get_collection_info()['count']} vectors")

    # BM25 service
    bm25_service = BM25Service()
    # Index documents from metadata
    metadata_path = DEFAULT_EMBEDDINGS_DIR / "embedding_metadata.jsonl"
    bm25_docs = []
    bm25_ids = []
    bm25_metadatas = []
    if metadata_path.exists():
        with open(metadata_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    m = json.loads(line)
                    bm25_docs.append(m.get("embedding_text", "") or m.get("original_text", ""))
                    bm25_ids.append(m.get("chunk_id", ""))
                    bm25_metadatas.append(m)
    bm25_service.index(bm25_ids, bm25_docs, bm25_metadatas)
    print(f"BM25 index built with {len(bm25_docs)} documents")

    # Hybrid retrieval service
    hybrid_service = HybridRetrievalService(
        embedding_service,
        vector_store,
        bm25_service,
        default_top_k=4,
    )

    # Reranker (optional)
    reranker_service = None
    try:
        reranker_service = RerankerService()
        reranker_service.load_model()
        print("Reranker loaded")
    except Exception as e:
        print(f"Reranker not available: {e}")
        reranker_service = None

    # Other services
    from app.services.document_loader import DocumentLoader
    from app.services.text_preprocessor import TextPreprocessor

    document_loader = DocumentLoader()
    text_preprocessor = TextPreprocessor()
    financial_query_analyzer = FinancialQueryAnalyzer()
    evidence_selector = EvidenceSelector()
    context_builder = ContextBuilder()
    citation_validator = CitationValidator()
    answer_validator = FinancialAnswerValidator()
    financial_quality_handler = FinancialQualityHandler()
    result_deduplicator = ResultDeduplicator()
    context_expander = ContextExpander()

    # RAG service
    rag_service = RAGService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        bm25_service=bm25_service,
        hybrid_retrieval_service=hybrid_service,
        reranker_service=reranker_service,
        document_loader=document_loader,
        text_preprocessor=text_preprocessor,
        financial_query_analyzer=financial_query_analyzer,
        evidence_selector=evidence_selector,
        context_builder=context_builder,
        citation_validator=citation_validator,
        answer_validator=answer_validator,
        financial_quality_handler=financial_quality_handler,
        result_deduplicator=result_deduplicator,
        context_expander=context_expander,
        llm_service=None,  # Will be set if LLM available
    )

    return rag_service


def print_result(result: dict, index: int):
    """Print a single retrieval result."""
    print(f"\n{'='*70}")
    print(f"Result #{index}")
    print(f"{'='*70}")
    print(f"  Similarity Score: {result.get('similarity_score', 'N/A')}")
    print(f"  Distance:         {result.get('distance', 'N/A')}")
    print(f"  Rank:             {result.rank}")
    print(f"  Chunk ID:         {result.chunk_id}")
    print(f"  Parent ID:        {result.parent_chunk_id or 'N/A'}")
    print(f"  Source File:      {result.source_filename}")
    print(f"  Document Title:   {result.document_title}")
    print(f"  Document Code:    {result.document_code}")
    print(f"  Category:         {result.category}")
    print(f"  Content Type:     {result.content_type}")
    print(f"  Effective Date:   {result.effective_date}")
    print(f"  Page:             {result.page_start} - {result.page_end}")
    print(f"  Source Pages:     {result.source_pages}")
    print(f"  Section Number:   {result.section_number or 'N/A'}")
    print(f"  Section Title:    {result.section_title or 'N/A'}")
    print(f"  Quality Flags:    {len(result.quality_flags)} flag(s)")
    print(f"  Retrieval Methods: {', '.join(result.retrieval_methods)}")
    print(f"\n  Content:")
    print(f"    {result.text}")
    print(f"{'='*70}")


def print_response(response: dict):
    """Print a complete retrieval response."""
    print(f"\n{'='*70}")
    print(f"QUERY: {response.original_query}")
    print(f"{'='*70}")
    print(f"  Normalized Query: {response.normalized_query}")
    print(f"  Requested Top-K:  {response.requested_top_k}")
    print(f"  Results Found:    {response.num_retrieved}")
    print(f"  Applied Filters:  {response.applied_filters}")
    print(f"  Applied Threshold: {response.applied_threshold or 'None'}")
    print(f"  Query Embedding Latency: {response.query_embedding_latency:.3f}s")
    print(f"  Vector Search Latency:   {response.vector_search_latency:.3f}s")
    print(f"  Total Latency:           {response.total_latency:.3f}s")
    print(f"{'='*70}")

    if response.num_retrieved == 0:
        print("\n  No results found.")
        return

    for i, result in enumerate(response.results, 1):
        print_result(result, i)


def interactive_mode(svc: RAGService):
    """Run interactive terminal mode."""
    print("\n" + "="*70)
    print("FINBASE FINANCIAL SUPPORT ASSISTANT - RETRIEVAL DEMO")
    print("="*70)
    print("Enter your financial questions below.")
    print("Type 'quit', 'exit', or 'q' to exit.")
    print("Type 'help' for available commands.")
    print("="*70 + "\n")

    while True:
        try:
            user_input = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n\nGoodbye!")
            break

        if not user_input:
            continue

        cmd = user_input.lower().strip()

        if cmd in ("quit", "exit", "q"):
            print("\nGoodbye!")
            break

        if cmd == "help":
            print("\nAvailable commands:")
            print("  help          - Show this help message")
            print("  quit/exit/q   - Exit the demo")
            print("  mode <name>   - Set retrieval mode (semantic, bm25, hybrid, hybrid_reranked, hybrid_reranked_expanded)")
            print("  top-k N       - Set default top-K (default: 4)")
            print("  threshold T   - Set default similarity threshold")
            print("  <question>    - Ask a financial question")
            continue

        if cmd.startswith("top-k "):
            try:
                svc.default_top_k = int(cmd.split()[1])
                print(f"Default top-K set to {svc.default_top_k}")
            except (ValueError, IndexError):
                print("Invalid top-K value. Usage: top-k <number>")
            continue

        if cmd.startswith("mode "):
            mode_name = cmd.split()[1]
            try:
                # Map mode name to RetrievalConfig
                from app.core.retrieval_config import get_config
                config = get_config(mode_name)
                svc.default_top_k = config.top_k
                svc.semantic_candidate_count = config.semantic_candidate_count
                svc.bm25_candidate_count = config.bm25_candidate_count
                svc.rrf_constant = config.rrf_constant
                svc.semantic_weight = config.semantic_weight
                svc.keyword_weight = config.keyword_weight
                print(f"Mode set to {mode_name} (top-K={svc.default_top_k})")
            except ValueError as e:
                print(f"Invalid mode: {e}")
            continue

        if cmd.startswith("threshold "):
            try:
                svc.default_threshold = float(cmd.split()[1])
                print(f"Default threshold set to {svc.default_threshold}")
            except (ValueError, IndexError):
                print("Invalid threshold value. Usage: threshold <number>")
            continue

        # Process the query
        response = svc.retrieve(user_input)
        print_response(response)


def single_query_mode(svc: RAGService, args):
    """Run single query mode."""
    response = svc.retrieve(
        args.question,
        top_k=args.top_k,
        category_filter=args.category,
        source_filename_filter=args.source,
        content_type_filter=args.content_type,
        similarity_threshold=args.threshold,
        enable_threshold_filter=args.threshold is not None,
    )

    if args.json:
        print(json.dumps(response.to_dict(), indent=2, ensure_ascii=False))
    else:
        print_response(response)


def main():
    parser = argparse.ArgumentParser(
        description="FinBase Financial Customer Support Assistant - Retrieval Demo"
    )
    parser.add_argument(
        "--question", type=str, default=None,
        help="Single question to ask (runs in single-query mode)",
    )
    parser.add_argument(
        "--top-k", type=int, default=4,
        help="Number of results to return (default: 4)",
    )
    parser.add_argument(
        "--mode", type=str, default="semantic",
        help="Retrieval mode (semantic, bm25, hybrid, hybrid_reranked, hybrid_reranked_expanded)",
    )
    parser.add_argument(
        "--category", type=str, default=None,
        help="Filter by financial category",
    )
    parser.add_argument(
        "--source", type=str, default=None,
        help="Filter by source filename (e.g., sample_1.pdf)",
    )
    parser.add_argument(
        "--content-type", type=str, default=None,
        help="Filter by content type (text, table, faq)",
    )
    parser.add_argument(
        "--threshold", type=float, default=None,
        help="Minimum similarity threshold",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output results as JSON",
    )
    args = parser.parse_args()

    # Initialize services
    emb_svc = EmbeddingService()
    emb_svc.load_model()

    vs = VectorStoreService()
    vs.initialize()

    bm25_svc = BM25Service()
    # Index all documents from metadata
    metadata_path = DEFAULT_EMBEDDINGS_DIR / "embedding_metadata.jsonl"
    bm25_docs = []
    bm25_ids = []
    bm25_metadatas = []
    with open(metadata_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                m = json.loads(line)
                bm25_docs.append(m.get("embedding_text", "") or m.get("original_text", ""))
                bm25_ids.append(m.get("chunk_id", ""))
                bm25_metadatas.append(m)
    bm25_svc.index(bm25_ids, bm25_docs, bm25_metadatas)
    print(f"BM25 index built with {len(bm25_docs)} documents")

    hs = HybridRetrievalService(
        emb_svc, vs, bm25_svc,
        default_top_k=args.top_k,
    )

    if args.question:
        single_query_mode(hs, args)
    else:
        interactive_mode(hs)


if __name__ == "__main__":
    main()