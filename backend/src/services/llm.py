"""Lazy model construction so keyless tests and deterministic demos can import the app."""

from __future__ import annotations

from functools import lru_cache

from langchain_openai import ChatOpenAI

from src.config import settings


class ModelConfigurationError(RuntimeError):
    """Raised only when an LLM-backed path is invoked without credentials."""


@lru_cache(maxsize=1)
def get_chat_model() -> ChatOpenAI:
    if not settings.openai_api_key:
        raise ModelConfigurationError(
            "This route requires OPENAI_API_KEY. The flagship demo, evaluations, and tests "
            "run with the deterministic planner and do not require paid credentials."
        )
    return ChatOpenAI(
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        api_key=settings.openai_api_key,
    )
