"""LLM factory reading provider, model, keys, and timeout from .env."""

import os
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from app.config import get_settings


def configure_langsmith() -> None:
    """Sync LangSmith env vars from Settings so LangChain/LangGraph traces work."""
    settings = get_settings()
    if settings.langchain_tracing_v2 and settings.langchain_api_key:
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_ENDPOINT"] = settings.langchain_endpoint
        os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
        os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project


def get_llm(timeout_override: float | None = None) -> BaseChatModel:
    """Return configured ChatGroq or ChatGoogleGenerativeAI instance."""
    configure_langsmith()
    settings = get_settings()
    timeout = timeout_override if timeout_override is not None else settings.llm_timeout_seconds
    provider = settings.llm_provider.strip().lower()

    if provider == "groq":
        return ChatGroq(
            model=settings.llm_model,
            api_key=settings.groq_api_key,
            temperature=0,
            timeout=timeout,
            max_retries=0,
        )

    if provider == "gemini":
        return ChatGoogleGenerativeAI(
            model=settings.llm_model,
            google_api_key=settings.google_api_key,
            temperature=0,
            timeout=timeout,
            max_retries=0,
        )

    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
