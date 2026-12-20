"""
Nodes of the chatbot graph.

Flow: understand -> retrieve -> generate -> validate -> finalize
The router functions at the bottom decide which node runs next. A draft that is
not found or not supported is retried once with more context, then the student
gets a clear "not found" reply instead of a made-up answer.
"""
import json
import re
from typing import TypedDict

from langchain_core.runnables import RunnableConfig

from .llm import get_llm
from .prompts import (ERROR_REPLIES, FALLBACK_REPLIES, GENERATE_PROMPT, GREETING_REPLIES,
                      LANGUAGE_INSTRUCTIONS, OUT_OF_SCOPE_REPLIES, UNDERSTAND_PROMPT,
                      VALIDATE_PROMPT)
from .retriever import get_retriever

MAX_ATTEMPTS = 2   # first try plus one retry with more context
K_FIRST = 4        # chunks given to the model on the first try
K_RETRY = 8        # chunks given to the model on the retry
NOT_FOUND = "NOT_FOUND"

INTENTS = {"document", "greeting", "other"}
LANGUAGES = set(LANGUAGE_INSTRUCTIONS)
CITATION_RE = re.compile(r"\[(\d+)\]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
HINGLISH_HINTS = {"kya", "hai", "hain", "kitne", "kitni", "kitna", "ka", "ki", "ke", "kab",
                  "batao", "btao", "mera", "meri", "kaun", "kaise", "hota", "hoga"}


class ChatState(TypedDict, total=False):
    question: str
    intent: str
    language: str
    search_query: str
    chunks: list
    attempts: int
    draft: str
    failed: bool
    valid: bool
    answer: str
    sources: list
    route: str


# ---------- Helpers ----------
def ask_llm(prompt: str) -> str:
    """Call the model and return its text. An empty reply counts as a failure."""
    content = get_llm().invoke(prompt).content
    if isinstance(content, list):  # some models return a list of content blocks
        content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
    text = (content or "").strip()
    if not text:
        raise RuntimeError("The model returned an empty reply")
    return text


def parse_json(text: str) -> dict:
    """Read the first JSON object in the text, even if it is wrapped in code fences."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("No JSON object found")
    return json.loads(text[start:end + 1])


def guess_language(text: str) -> str:
    """Rough guess from the text itself, used when the model's answer cannot be trusted."""
    if DEVANAGARI_RE.search(text):
        return "hindi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "hinglish" if words & HINGLISH_HINTS else "english"


def resolve_language(question: str, model_language: str | None) -> str:
    """
    Decide the reply language. The script of the question settles the clear cases,
    because the model often calls Hinglish "hindi".
    """
    if DEVANAGARI_RE.search(question):
        return "hindi"
    if model_language == "hindi":
        return "hinglish"  # Hindi written in Latin letters is Hinglish
    if model_language == "english" and guess_language(question) == "hinglish":
        return "hinglish"
    return model_language if model_language in LANGUAGES else guess_language(question)


def format_context(chunks: list) -> str:
    return "\n\n".join(
        f"[{number}] Source: {c.title}, page {c.page_number}\n{c.text}"
        for number, c in enumerate(chunks, start=1)
    )


def valid_citations(text: str, chunk_count: int) -> list[int]:
    """Citation numbers in the text that point to a real chunk, without duplicates."""
    return sorted({int(n) for n in CITATION_RE.findall(text) if 1 <= int(n) <= chunk_count})


# ---------- Nodes ----------
def understand(state: ChatState) -> dict:
    question = state["question"]
    try:
        data = parse_json(ask_llm(UNDERSTAND_PROMPT.format(question=question)))
        intent = data.get("intent") if data.get("intent") in INTENTS else "document"
        language = resolve_language(question, data.get("language"))
        raw_query = data.get("search_query") or ""
        # The model sometimes returns a list of keywords instead of one string.
        query = " ".join(map(str, raw_query)) if isinstance(raw_query, list) else str(raw_query)
        query = query.strip()
    except Exception:
        # If the model is unavailable, continue with safe defaults.
        intent, language, query = "document", guess_language(question), ""
    if intent == "document" and not query:
        query = question
    return {"intent": intent, "language": language, "search_query": query, "attempts": 0}


def retrieve(state: ChatState, config: RunnableConfig) -> dict:
    retriever = get_retriever(config["configurable"]["db"])
    k = K_FIRST if state.get("attempts", 0) == 0 else K_RETRY
    query = state.get("search_query") or state["question"]
    chunks = retriever.search(query, k=k)
    if not chunks and query != state["question"]:
        chunks = retriever.search(state["question"], k=k)
    return {"chunks": chunks}


def generate(state: ChatState) -> dict:
    prompt = GENERATE_PROMPT.format(
        language=LANGUAGE_INSTRUCTIONS[state["language"]],
        context=format_context(state["chunks"]),
        question=state["question"],
    )
    try:
        return {"draft": ask_llm(prompt), "failed": False}
    except Exception:
        return {"draft": "", "failed": True}


def validate(state: ChatState) -> dict:
    draft, chunks = state["draft"], state["chunks"]
    if not valid_citations(draft, len(chunks)):
        return {"valid": False}  # an answer without a source is never accepted
    try:
        prompt = VALIDATE_PROMPT.format(context=format_context(chunks),
                                        question=state["question"], answer=draft)
        supported = parse_json(ask_llm(prompt)).get("supported")
        return {"valid": supported is True or str(supported).lower() == "true"}
    except Exception:
        return {"valid": True}  # the checker is unavailable, but the answer is cited


def bump_attempt(state: ChatState) -> dict:
    return {"attempts": state["attempts"] + 1}


def finalize(state: ChatState) -> dict:
    chunks = state["chunks"]
    sources, seen = [], set()
    for number in valid_citations(state["draft"], len(chunks)):
        chunk = chunks[number - 1]
        key = (chunk.document_id, chunk.page_number)
        if key not in seen:
            seen.add(key)
            sources.append({"title": chunk.title, "page": chunk.page_number,
                            "document_id": chunk.document_id, "chunk_id": chunk.chunk_id})
    return {"answer": state["draft"], "sources": sources, "route": "rag"}


def _fixed_reply(replies: dict, route: str):
    def node(state: ChatState) -> dict:
        return {"answer": replies[state["language"]], "sources": [], "route": route}
    return node


fallback = _fixed_reply(FALLBACK_REPLIES, "fallback")
smalltalk = _fixed_reply(GREETING_REPLIES, "greeting")
out_of_scope = _fixed_reply(OUT_OF_SCOPE_REPLIES, "other")
unavailable = _fixed_reply(ERROR_REPLIES, "error")


# ---------- Routers ----------
def route_after_understand(state: ChatState) -> str:
    return {"document": "retrieve", "greeting": "smalltalk"}.get(state["intent"], "out_of_scope")


def route_after_retrieve(state: ChatState) -> str:
    return "generate" if state["chunks"] else "fallback"


def can_retry(state: ChatState) -> bool:
    return state["attempts"] + 1 < MAX_ATTEMPTS


def route_after_generate(state: ChatState) -> str:
    if state.get("failed"):
        return "unavailable"
    if state["draft"].upper().startswith(NOT_FOUND):
        return "retry" if can_retry(state) else "fallback"
    return "validate"


def route_after_validate(state: ChatState) -> str:
    if state["valid"]:
        return "finalize"
    return "retry" if can_retry(state) else "fallback"