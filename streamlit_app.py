"""FinBase Streamlit Community Cloud entry point.

The RAG bundle is shared/cached, while each Streamlit browser session owns a
different RAG session ID and message list. A lock serializes calls into the
shared RAG pipeline because several internal retrieval helpers are mutable.
"""

import os

# Set numerical thread caps before importing Streamlit or any ML libraries.
for _name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_name] = "1"

from pathlib import Path
import logging
import re
import subprocess
import sys
import tempfile
import threading
import uuid

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
_local_vector_db = BACKEND / "vector_store" / "chroma.sqlite3"
os.environ.setdefault(
    "VECTOR_STORE_DIR",
    str(BACKEND / "vector_store" if _local_vector_db.is_file() else Path(tempfile.gettempdir()) / "finbase_vector_store"),
)
os.environ.setdefault("EMBEDDINGS_DIR", str(BACKEND / "data" / "embeddings"))
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv

# Local .env is supported without reading or modifying its contents. Provider
# environment variables take precedence; Streamlit secrets fill missing vars.
load_dotenv(ROOT / ".env", override=False)

import streamlit as st

try:
    for _secret_name in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        if not os.getenv(_secret_name):
            _secret_value = st.secrets.get(_secret_name)
            if _secret_value:
                os.environ[_secret_name] = str(_secret_value)
except Exception:
    # Missing local secrets.toml is normal; the environment/.env may be used.
    pass
os.environ.setdefault("GEMINI_MODEL", "gemini-3.5-flash-lite")

from app.core.config import AppConfig
from app.services.rag_service_factory import build_rag_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("finbase.streamlit")
EXPECTED_VECTOR_COUNT = 1254

CATEGORIES = {
    "Fixed Deposits & Wealth Products": [
        "What is the minimum fixed deposit amount?",
        "How does a fixed deposit renewal work?",
    ],
    "Payments, UPI & Refund Settlement": [
        "What happens when a UPI payment fails?",
        "How long does a UPI refund take?",
    ],
    "Credit Cards": [
        "What is the credit card dispute window?",
        "How do I report a lost credit card?",
    ],
    "Savings Accounts & Banking Operations": [
        "What are the savings account requirements?",
        "What is the minimum balance requirement?",
    ],
    "Personal Loans": [
        "What are the personal loan foreclosure charges?",
        "What are the part-prepayment rules?",
    ],
    "KYC, Compliance & Security": [
        "What documents are required for KYC?",
        "How can I update my KYC details?",
    ],
}


def _rss_mb() -> float:
    """Current process RSS in MiB; used for measured startup/query logging."""
    import psutil

    return psutil.Process().memory_info().rss / (1024 * 1024)


@st.cache_resource(show_spinner="Loading FinBase retrieval models…")
def get_shared_resources():
    """Load CPU models and retrieval services once for all app sessions."""
    config = AppConfig()
    vector_dir = Path(config.vector_store_dir)
    embedding_dir = Path(config.embeddings_dir)
    db_file = vector_dir / "chroma.sqlite3"
    if not db_file.is_file():
        required = (
            embedding_dir / "embeddings.npy",
            embedding_dir / "embedding_metadata.jsonl",
            embedding_dir / "embedding_manifest.json",
            embedding_dir / "embedding_summary.json",
        )
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            raise RuntimeError("Authorized precomputed embedding artifacts are missing.")
        command = [
            sys.executable,
            str(BACKEND / "scripts" / "build_vector_store.py"),
            "--embeddings-dir", str(embedding_dir),
            "--persistence-dir", str(vector_dir),
            "--collection-name", "finbase_financial_kb",
        ]
        subprocess.run(command, cwd=ROOT, check=True, timeout=300, capture_output=True, text=True)

    bundle = build_rag_service(
        persistence_dir=str(vector_dir),
        embeddings_dir=str(embedding_dir),
        with_llm=True,
        with_reranker=True,
        verbose=False,
    )
    count = bundle["vector_store"].get_collection_info().get("count")
    if count != EXPECTED_VECTOR_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_VECTOR_COUNT} vectors; found {count}.")
    if bundle.get("llm_service") is None:
        raise RuntimeError("Gemini service is not configured. Add GEMINI_API_KEY in secrets.")
    log.info("RAG resources ready; process RSS after model initialization: %.1f MiB", _rss_mb())
    # The RAG pipeline has mutable shared selection settings; serialize turns.
    return bundle, threading.RLock()


def _new_server_session(bundle, lock):
    with lock:
        return bundle["session_manager"].create_session().session_id


def _start_new_conversation(bundle, lock):
    old_id = st.session_state.get("finbase_session_id")
    with lock:
        if old_id:
            bundle["session_manager"].delete_session(old_id)
        st.session_state.finbase_session_id = bundle["session_manager"].create_session().session_id
    st.session_state.finbase_messages = []
    st.session_state.finbase_category = next(iter(CATEGORIES))


def _render_citations(result):
    answer = result.get("answer") or {}
    citations = answer.get("citations") or []
    sources = {s.get("source_id"): s for s in result.get("sources", []) if s.get("source_id")}
    if not citations:
        if answer.get("status") not in ("needs_clarification", "error"):
            st.caption("No validated source citation was returned for this response.")
        return

    st.markdown("**Sources from policy documents**")
    for citation in citations:
        source_id = citation.get("source_id", "Source")
        source = sources.get(source_id, {})
        title = citation.get("document_title") or source.get("document_title") or citation.get("source_filename") or source_id
        with st.expander(f"{source_id} · {title}"):
            filename = citation.get("source_filename") or source.get("source_filename")
            if filename:
                st.caption(f"File: {filename}")
            section = citation.get("section_title") or source.get("section_title")
            section_number = citation.get("section_number") or source.get("section_number")
            if section or section_number:
                st.caption("Section: " + " · ".join(str(x) for x in (section_number, section) if x))
            verified_pages = source.get("verified_source_pages") or []
            if source.get("page_verified") and verified_pages:
                st.caption("Verified page(s): " + ", ".join(str(p) for p in verified_pages))
            else:
                st.caption("Page number not verified.")
            excerpt = source.get("text") or citation.get("supporting_claim") or "No supporting excerpt was returned."
            st.markdown("**Supporting excerpt**")
            st.write(excerpt)


def _render_message(message):
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            st.markdown(message["content"])
            return
        result = message.get("result") or {}
        answer = result.get("answer") or {}
        status = answer.get("status", "answered")
        if status == "error":
            st.error(message["content"])
        else:
            display_text = re.sub(
                r"\bpages?\s+\d+(?:\s*(?:-|–|to)\s*\d+)?\b",
                "see citation details",
                message["content"],
                flags=re.IGNORECASE,
            )
            st.markdown(display_text)
            st.caption(f"Status: {status.replace('_', ' ').title()}")
        for limitation in result.get("limitations") or answer.get("limitations") or []:
            st.warning(limitation)
        _render_citations(result)


def _submit_question(question, bundle, lock):
    question = question.strip()
    if not question:
        return
    st.session_state.finbase_messages.append({"role": "user", "content": question})
    try:
        with st.spinner("Searching policy sources and preparing a grounded response…"):
            with lock:
                result = bundle["rag_service"].answer_question(
                    question,
                    session_id=st.session_state.finbase_session_id,
                    retrieval_mode="hybrid",
                    candidate_top_k=AppConfig().retrieval_candidate_pool_size,
                    enable_reranking=True,
                    enable_conversation_memory=True,
                    context_expansion=False,
                    duplicate_suppression=True,
                    enable_verified_pages=True,
                    enable_currency_normalization=True,
                    policy_section_bonus=AppConfig().policy_section_bonus,
                )
        answer = result.get("answer") or {}
        text = answer.get("answer") or "The assistant could not produce a response. Please try again."
        if answer.get("status") == "error":
            text = answer.get("answer") or text
        st.session_state.finbase_messages.append({"role": "assistant", "content": text, "result": result})
        log.info("RAG turn complete; process RSS after query: %.1f MiB", _rss_mb())
    except Exception as exc:
        # Do not include exception bodies that could contain request or credential data.
        log.error("RAG turn failed (%s)", type(exc).__name__)
        safe_error = "FinBase could not complete that request. Please try again, or start a new conversation."
        st.session_state.finbase_messages.append({"role": "assistant", "content": safe_error, "result": {"answer": {"status": "error"}}})


st.set_page_config(page_title="FinBase · Financial Support", page_icon="🏦", layout="wide")
st.markdown(
    """<style>
    .stApp { background: #f3f7f9; color: #102a43; }
    [data-testid="stSidebar"] { background: #102a43; }
    [data-testid="stSidebar"] * { color: #f3f8fa !important; }
    [data-testid="stSidebar"] button { background: #1c4056 !important; color: #f3f8fa !important; border: 1px solid #35566b !important; }
    [data-testid="stSidebar"] button p { color: #f3f8fa !important; }
    [data-testid="stSidebar"] [data-testid="stBaseButton-primary"] { background: #11a89b !important; border-color: #11a89b !important; }
    [data-testid="stSidebar"] [data-testid="stSelectbox"] input { background: #e7f0f3 !important; color: #102a43 !important; -webkit-text-fill-color: #102a43 !important; }
    [data-testid="stSidebar"] [data-baseweb="select"] > div { background: #e7f0f3 !important; }
    [data-testid="stSidebar"] [data-baseweb="select"] * { color: #102a43 !important; }
    .finbase-brand { font-size: 2rem; font-weight: 800; letter-spacing: -.04em; color: #fff; }
    .finbase-brand span { color: #40d1c0; }
    .finbase-kicker { color: #9db9c8; font-size: .72rem; letter-spacing: .14em; font-weight: 700; }
    .finbase-card { background: white; border: 1px solid #d7e3e9; border-radius: 16px; padding: 1rem 1.2rem; }
    div[data-testid="stChatMessage"] { border: 1px solid #e0e9ed; border-radius: 14px; background: white; }
    </style>""",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown('<div class="finbase-brand">finbase<span>.</span></div><div class="finbase-kicker">FINANCIAL SUPPORT</div>', unsafe_allow_html=True)
    st.markdown("---")
    st.subheader("Support categories")
    chosen = st.selectbox("Choose a category", list(CATEGORIES), key="category_picker", label_visibility="collapsed")
    st.markdown("**Suggested questions**")
    for index, suggestion in enumerate(CATEGORIES[chosen]):
        if st.button(suggestion, key=f"suggestion_{index}", use_container_width=True):
            st.session_state.finbase_pending_question = suggestion
    st.markdown("---")
    if st.button("＋  New conversation", type="primary", use_container_width=True):
        st.session_state.finbase_new_requested = True
    st.markdown("---")
    st.warning("Never share passwords, PINs, OTPs, or sensitive account information.")
    st.caption("Answers are informational. Review cited policy conditions and exceptions.")

st.title("FinBase Customer Support")
st.caption("Policy-grounded answers from available FinBase documents")

if not os.getenv("GEMINI_API_KEY"):
    st.error("Gemini is not configured. Add `GEMINI_API_KEY` to local `.streamlit/secrets.toml` or the hosting secrets panel.")
    st.stop()

try:
    with st.spinner("Preparing secure policy retrieval…"):
        shared_bundle, shared_lock = get_shared_resources()
except Exception as exc:
    log.error("RAG initialization failed (%s)", type(exc).__name__)
    st.error("FinBase could not initialize its policy services. Verify the authorized embedding artifacts and secrets, then restart the app.")
    st.stop()

if "finbase_session_id" not in st.session_state:
    st.session_state.finbase_session_id = _new_server_session(shared_bundle, shared_lock)
    st.session_state.finbase_messages = []
if "finbase_messages" not in st.session_state:
    st.session_state.finbase_messages = []
if "finbase_category" not in st.session_state:
    st.session_state.finbase_category = next(iter(CATEGORIES))

if st.session_state.pop("finbase_new_requested", False):
    _start_new_conversation(shared_bundle, shared_lock)
    st.rerun()

if not st.session_state.finbase_messages:
    st.markdown(
        '<div class="finbase-card"><b>How can we help today?</b><br/>Choose a category or ask a question about a FinBase product or policy.</div>',
        unsafe_allow_html=True,
    )

for _message in st.session_state.finbase_messages:
    _render_message(_message)

_pending = st.session_state.pop("finbase_pending_question", None)
_typed = st.chat_input("Ask about a FinBase product or policy…")
_question = _typed or _pending
if _question:
    _submit_question(_question, shared_bundle, shared_lock)
    st.rerun()
