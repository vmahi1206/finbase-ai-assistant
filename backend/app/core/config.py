"""
Application Configuration for FinBase Financial Customer Support Assistant

Loads configuration from environment variables (.env file).
API keys and sensitive values are loaded from environment and never hardcoded.
"""

import os
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv


# Load environment variables from .env file in project root
# backend/app/core/config.py -> parents[3] is the project root
project_root = Path(__file__).resolve().parents[3]
env_path = project_root / ".env"
if env_path.exists():
    load_dotenv(env_path, override=False)


class AppConfig:
    """Application configuration loaded from environment variables."""

    def __init__(self):
        # LLM Configuration
        # Primary variables: GEMINI_API_KEY and GEMINI_MODEL
        # Backward-compatible aliases: LLM_API_KEY and LLM_MODEL
        self.llm_api_key: Optional[str] = (
            os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY")
        )
        self.llm_model: str = (
            os.getenv("GEMINI_MODEL") or os.getenv("LLM_MODEL") or "gemini-1.5-flash"
        )
        self.llm_temperature: float = float(os.getenv("LLM_TEMPERATURE", "0.0"))
        self.llm_max_output_tokens: int = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "1024"))
        self.llm_timeout_seconds: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
        self.llm_max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "3"))

        # Retrieval Configuration
        self.retrieval_mode: str = os.getenv("RETRIEVAL_MODE", "hybrid")
        self.retrieval_top_k: int = int(os.getenv("RETRIEVAL_TOP_K", "4"))
        self.similarity_threshold: Optional[float] = None
        env_threshold = os.getenv("SIMILARITY_THRESHOLD")
        if env_threshold:
            try:
                self.similarity_threshold = float(env_threshold)
            except ValueError:
                pass  # Leave as None if invalid

        # Context Configuration
        # Keep Phase 7B E1 financial evidence budget as the default.
        self.max_context_tokens: int = int(os.getenv("MAX_CONTEXT_TOKENS", "1500"))
        self.max_context_chunks: int = int(os.getenv("MAX_CONTEXT_CHUNKS", "5"))
        # Phase 11 condition companions reduced held-out evidence coverage; keep E1 as default.
        self.condition_aware_context_enabled: bool = os.getenv("CONDITION_AWARE_CONTEXT_ENABLED", "false").lower() in {"1", "true", "yes"}

        # Phase 7B E1 retrieval configuration
        self.retrieval_candidate_pool_size: int = int(os.getenv("RETRIEVAL_CANDIDATE_POOL_SIZE", "30"))
        self.reranker_enabled: bool = os.getenv("RERANKER_ENABLED", "true").lower() in {"1", "true", "yes"}
        self.policy_section_bonus: float = float(os.getenv("POLICY_SECTION_BONUS", "0.15"))

        # Conversation configuration (Phase 8)
        self.conversation_memory_enabled: bool = os.getenv("CONVERSATION_MEMORY_ENABLED", "true").lower() in {"1", "true", "yes"}
        self.conversation_window_size: int = int(os.getenv("CONVERSATION_WINDOW_SIZE", "6"))
        self.conversation_token_budget: int = int(os.getenv("CONVERSATION_TOKEN_BUDGET", "800"))
        self.session_timeout_minutes: int = int(os.getenv("SESSION_TIMEOUT_MINUTES", "30"))
        self.max_active_sessions: int = int(os.getenv("MAX_ACTIVE_SESSIONS", "100"))
        self.max_session_messages: int = int(os.getenv("MAX_SESSION_MESSAGES", "40"))
        self.query_rewriting_enabled: bool = os.getenv("QUERY_REWRITING_ENABLED", "true").lower() in {"1", "true", "yes"}
        self.selective_llm_rewriting_enabled: bool = os.getenv("SELECTIVE_LLM_REWRITING_ENABLED", "false").lower() in {"1", "true", "yes"}
        self.sensitive_data_redaction_enabled: bool = os.getenv("SENSITIVE_DATA_REDACTION_ENABLED", "true").lower() in {"1", "true", "yes"}
        self.max_user_input_length: int = int(os.getenv("MAX_USER_INPUT_LENGTH", "4000"))
        self.app_host = os.getenv("APP_HOST", "127.0.0.1")
        self.app_port = int(os.getenv("PORT") or os.getenv("APP_PORT", "8000"))
        cors_value = os.getenv("CORS_ORIGINS")
        # A configured production allowlist is authoritative; otherwise permit local Vite.
        local_frontend_origins = [
            "http://localhost:5173", "http://127.0.0.1:5173",
            "http://localhost:4173", "http://127.0.0.1:4173",
        ]
        origins = cors_value.split(",") if cors_value else local_frontend_origins
        self.cors_origins = list(dict.fromkeys(x.strip() for x in origins if x.strip()))
        self.vector_store_dir = os.getenv("VECTOR_STORE_DIR", "backend/vector_store")
        self.embeddings_dir = os.getenv("EMBEDDINGS_DIR", "backend/data/embeddings")
        self.frontend_dist_dir = os.getenv("FRONTEND_DIST_DIR", "frontend/dist")
        self.max_input_length = int(os.getenv("MAX_INPUT_LENGTH", str(self.max_user_input_length)))
        self.max_concurrent_requests = int(os.getenv("MAX_CONCURRENT_REQUESTS", "4"))
        self.rate_limit_requests = int(os.getenv("RATE_LIMIT_REQUESTS", "20"))
        self.rate_limit_window_seconds = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
        self.app_name = "FinBase Customer Support API"

    @property
    def is_configured(self) -> bool:
        """Check if required configuration is present."""
        return bool(self.llm_api_key)

    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary (excluding sensitive values)."""
        return {
            "llm_model": self.llm_model,
            "llm_temperature": self.llm_temperature,
            "llm_max_output_tokens": self.llm_max_output_tokens,
            "llm_timeout_seconds": self.llm_timeout_seconds,
            "llm_max_retries": self.llm_max_retries,
            "retrieval_mode": self.retrieval_mode,
            "retrieval_top_k": self.retrieval_top_k,
            "similarity_threshold": self.similarity_threshold,
            "max_context_tokens": self.max_context_tokens,
            "max_context_chunks": self.max_context_chunks,
            "condition_aware_context_enabled": self.condition_aware_context_enabled,
            "retrieval_candidate_pool_size": self.retrieval_candidate_pool_size,
            "reranker_enabled": self.reranker_enabled,
            "policy_section_bonus": self.policy_section_bonus,
            "conversation_memory_enabled": self.conversation_memory_enabled,
            "conversation_window_size": self.conversation_window_size,
            "conversation_token_budget": self.conversation_token_budget,
            "session_timeout_minutes": self.session_timeout_minutes,
            "max_active_sessions": self.max_active_sessions,
            "max_session_messages": self.max_session_messages,
            "query_rewriting_enabled": self.query_rewriting_enabled,
            "selective_llm_rewriting_enabled": self.selective_llm_rewriting_enabled,
            "sensitive_data_redaction_enabled": self.sensitive_data_redaction_enabled,
            "max_user_input_length": self.max_user_input_length,
            "llm_api_key_configured": bool(self.llm_api_key),
        }


# Global config instance
config = AppConfig()


if __name__ == "__main__":
    print("LLM Model:", config.llm_model)
    print("LLM Temperature:", config.llm_temperature)
    print("LLM Max Output Tokens:", config.llm_max_output_tokens)
    print("LLM Timeout Seconds:", config.llm_timeout_seconds)
    print("LLM Max Retries:", config.llm_max_retries)
    print("Retrieval Mode:", config.retrieval_mode)
    print("Retrieval Top K:", config.retrieval_top_k)
    print("Similarity Threshold:", config.similarity_threshold)
    print("Max Context Tokens:", config.max_context_tokens)
    print("Max Context Chunks:", config.max_context_chunks)
    print("LLM API Key Configured:", config.is_configured)
