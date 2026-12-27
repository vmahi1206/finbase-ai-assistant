"""
FinBase Terminal Chatbot using the complete RAGService.

Displays actual Gemini-generated answers with source citations, page numbers,
sections, status, limitations, latency and token usage.

Usage:
    python -m backend.scripts.chat_with_finbase
    python -m backend.scripts.chat_with_finbase --question "What is the credit card dispute window?"

Commands: /help, /new, /clear, /history, /session, /debug, /exit
"""

import argparse
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))

from app.services.rag_service_factory import build_rag_service


def format_response(response: dict) -> str:
    """Format a complete RAG response for terminal display."""
    answer = response.get("answer", {})
    timing = response.get("metadata", {}).get("timing", {})
    lines = []
    lines.append("-" * 70)
    lines.append(f"FinBase Assistant [{answer.get('status', 'unknown')}]")
    lines.append("-" * 70)
    lines.append(answer.get("answer", "") or "(no answer generated)")

    cites = answer.get("citations", [])
    if cites:
        lines.append("\nSources:")
        for c in cites:
            pages = c.get("source_pages") or []
            page_str = ", ".join(str(p) for p in pages) if pages else (
                str(c.get("page_start")) if c.get("page_start") is not None else "?"
            )
            section = c.get("section_number") or ""
            section_title = c.get("section_title") or ""
            section_str = f" | {section} {section_title}".strip() if (section or section_title) else ""
            lines.append(
                f"  [{c.get('source_id')}] {c.get('source_filename')} | Page(s): {page_str}{section_str}"
            )

    if answer.get("clarification_question"):
        lines.append(f"\nClarification: {answer['clarification_question']}")
    if answer.get("limitations"):
        lines.append("\nLimitations:")
        for lim in answer["limitations"]:
            lines.append(f"  - {lim}")

    token_usage = answer.get("token_usage") or {}
    lines.append(
        f"\nLatency: total={timing.get('total_latency', 0):.2f}s "
        f"(retrieval={timing.get('retrieval_latency', 0):.2f}s, "
        f"llm={timing.get('llm_latency', 0):.2f}s) | "
        f"Tokens: in={token_usage.get('input_tokens')}, out={token_usage.get('output_tokens')}"
    )
    lines.append("-" * 70)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="FinBase Terminal Chatbot")
    parser.add_argument("--question", type=str, default=None, help="Ask a single question and exit")
    args = parser.parse_args()

    print("=" * 70)
    print("FINBASE FINANCIAL CUSTOMER SUPPORT CHATBOT")
    print("=" * 70)
    print("Initializing services (existing vector store, no rebuild)...")
    components = build_rag_service(
        with_reranker=True,
        max_context_chunks=5,
        max_context_tokens=1500,
        policy_section_bonus=0.15,
        verbose=True,
    )
    rag_service = components["rag_service"]
    sessions = components["session_manager"]
    if not components["llm_service"]:
        print("ERROR: LLM service is not available. Check GEMINI_API_KEY and model availability.")
        sys.exit(1)

    selected = {
        "candidate_top_k": 30,
        "enable_reranking": True,
        "enable_verified_pages": True,
        "enable_currency_normalization": True,
        "policy_section_bonus": 0.15,
    }
    if args.question:
        session = sessions.create_session()
        response = rag_service.answer_question(args.question, session_id=session.session_id, **selected)
        print(f"\nYou: {args.question}")
        print(format_response(response))
        return

    current = sessions.create_session()
    debug = False
    print("\nType /help for commands. Session: " + current.session_id + "\n")
    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break
        if not user_input:
            continue
        if user_input.lower() in ("/exit", "/quit"):
            print("Goodbye!")
            break
        if user_input.lower() == "/help":
            print("Commands: /help, /new (new session), /clear (clear current history), /history, /session, /debug, /exit")
            continue
        if user_input.lower() == "/new":
            current = sessions.create_session()
            print(f"Started new session: {current.session_id}")
            continue
        if user_input.lower() == "/clear":
            try:
                sessions.clear_history(current.session_id)
                print("Current session history and pending clarification cleared.")
            except KeyError:
                current = sessions.create_session()
                print("Previous session expired. Started a fresh session.")
            continue
        if user_input.lower() == "/session":
            print(f"Current session: {current.session_id}")
            continue
        if user_input.lower() == "/history":
            try:
                messages = sessions.list_messages(current.session_id)
                if not messages:
                    print("(No stored messages.)")
                for msg in messages:
                    safe = msg.content.replace("\r", " ").replace("\n", " ")
                    print(f"{msg.role.value}: {safe}")
            except KeyError:
                print("Session expired or unavailable.")
            continue
        if user_input.lower() == "/debug":
            debug = not debug
            print(f"Safe diagnostics: {'ON' if debug else 'OFF'}")
            continue
        response = rag_service.answer_question(user_input, session_id=current.session_id, **selected)
        print(format_response(response))
        if debug:
            print("Safe diagnostics:")
            print(f"  original_question: {response.get('original_question', '')}")
            print(f"  rewritten_question: {response.get('rewritten_question', '')}")
            print(f"  rewrite_method: {response.get('rewrite_method', 'none')}")
            print(f"  retrieval mode: {response.get('retrieval_mode', 'hybrid')}")


if __name__ == "__main__":
    main()
