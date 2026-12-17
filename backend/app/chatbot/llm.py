"""Shared Groq chat model used by every node of the chatbot."""
from functools import lru_cache

from langchain_groq import ChatGroq

from ..config import GROQ_API_KEY, LLM_MODEL


@lru_cache(maxsize=1)
def get_llm() -> ChatGroq:
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is empty. Add it to the .env file.")
    return ChatGroq(
        model=LLM_MODEL,
        api_key=GROQ_API_KEY,
        temperature=0,
        max_retries=2,
        timeout=30,
    )