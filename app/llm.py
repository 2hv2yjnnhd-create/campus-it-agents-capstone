"""LLM factory. Swap providers with LLM_PROVIDER without touching agent code."""
from functools import lru_cache

from app import config


def is_mock() -> bool:
    return config.LLM_PROVIDER == "mock"


@lru_cache(maxsize=1)
def get_llm():
    if config.LLM_PROVIDER == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=config.OPENAI_MODEL)
    if config.LLM_PROVIDER == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=config.ANTHROPIC_MODEL, temperature=0, max_tokens=1024)
    if config.LLM_PROVIDER == "mock":
        return None
    raise ValueError(f"Unknown LLM_PROVIDER '{config.LLM_PROVIDER}'")
