"""Shared LLM factory — Groq, Google Gemini, or OpenAI."""

import os
from typing import Any, Optional

from backend.app.core.config import settings
from backend.app.core.logging import logger


def _secret_value(value: Any) -> str:
    if value is None:
        return ""
    try:
        return value.get_secret_value()
    except Exception:
        return str(value) if value else ""


def get_llm() -> Optional[Any]:
    provider = (settings.LLM_PROVIDER or "groq").lower().strip()

    if provider == "groq":
        api_key = os.getenv("GROQ_API_KEY") or _secret_value(getattr(settings, "GROQ_API_KEY", None))
        if not api_key or len(api_key) < 10:
            logger.warning("GROQ_API_KEY missing; LLM unavailable.")
            return None
        try:
            from langchain_groq import ChatGroq

            return ChatGroq(
                model=settings.LLM_MODEL or "llama-3.3-70b-versatile",
                temperature=0.0,
                groq_api_key=api_key,
                max_tokens=settings.LLM_MAX_TOKENS,
            )
        except Exception as e:
            logger.warning(f"Could not initialize ChatGroq: {e}")
            return None

    if provider in ("google", "gemini", "google_genai"):
        api_key = _secret_value(settings.GOOGLE_API_KEY)
        if not api_key or len(api_key) < 10:
            return None
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=settings.LLM_MODEL,
                temperature=settings.LLM_TEMPERATURE,
                max_output_tokens=settings.LLM_MAX_TOKENS,
                google_api_key=api_key,
            )
        except Exception as e:
            logger.warning(f"Could not initialize ChatGoogleGenerativeAI: {e}")
            return None

    if provider == "openai":
        api_key = _secret_value(settings.OPENAI_API_KEY)
        if not api_key or len(api_key) < 10:
            return None
        try:
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=settings.LLM_MODEL,
                temperature=settings.LLM_TEMPERATURE,
                api_key=api_key,
                base_url=settings.OPENAI_BASE_URL,
                max_tokens=settings.LLM_MAX_TOKENS,
            )
        except Exception as e:
            logger.warning(f"Could not initialize ChatOpenAI: {e}")
            return None

    logger.warning(f"Unknown LLM_PROVIDER={provider!r}; LLM unavailable.")
    return None
