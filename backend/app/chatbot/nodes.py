"""
Nodes of the chatbot graph.

Flow: understand -> (lookup | retrieve) -> generate -> validate -> finalize
Questions about the timetable, exams, scholarships and similar topics are answered
from the database (lookup). Everything else is answered from the documents
(retrieve). The router functions at the bottom decide which node runs next. A
document answer that is not found or not supported is retried once with more
context, then the student gets a clear "not found" reply instead of a made-up one.
"""
import json
import re
from typing import TypedDict

from langchain_core.runnables import RunnableConfig

from .llm import get_llm
from . import lookups
from .prompts import (ERROR_REPLIES, FALLBACK_REPLIES, GENERATE_PROMPT, GREETING_REPLIES,
                      LANGUAGE_INSTRUCTIONS, OUT_OF_SCOPE_REPLIES, PROFILE_REPLIES,
                      UNDERSTAND_PROMPT, VALIDATE_PROMPT)
from .retriever import RetrievedChunk, get_retriever

MAX_ATTEMPTS = 2   # first try plus one retry with more context
K_FIRST = 4        # chunks given to the model on the first try
K_RETRY = 8        # chunks given to the model on the retry
NOT_FOUND = "NOT_FOUND"

INTENTS = {"database", "document", "greeting", "other"}
LANGUAGES = set(LANGUAGE_INSTRUCTIONS)
CITATION_RE = re.compile(r"\[(\d+)\]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
HINGLISH_HINTS = {"kya", "hai", "hain", "kitne", "kitni", "kitna", "ka", "ki", "ke", "kab",
                  "batao", "btao", "mera", "meri", "kaun", "kaise", "hota", "hoga"}


class ChatState(TypedDict, total=False):
    question: str
    student: dict          # department_id, department_code, semester (empty if not logged in)
    intent: str
    topic: str
    filters: dict          # semester, day, name found in the question
    needs_profile: bool
    llm_down: bool         # the model could not be reached while reading the question
    source_kind: str       # "database" when the context comes from the database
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
    blocks = []
    for number, c in enumerate(chunks, start=1):
        where = c.title if c.doc_type == "database" else f"{c.title}, page {c.page_number}"
        blocks.append(f"[{number}] Source: {where}\n{c.text}")
    return "\n\n".join(blocks)


def describe_student(student: dict) -> str:
    if not student:
        return "not logged in (branch and semester unknown)"
    parts = [student.get("department_code"),
             f"semester {student['semester']}" if student.get("semester") else None]
    return ", ".join(p for p in parts if p) or "logged in (branch and semester not set)"


def text_or_none(value) -> str | None:
    text = str(value).strip() if value is not None else ""
    return None if text.lower() in {"", "none", "null"} else text


def clean_filters(data: dict) -> dict:
    try:
        semester = int(data.get("semester"))
        semester = semester if 1 <= semester <= 8 else None
    except (TypeError, ValueError):
        semester = None
    return {"semester": semester,
            "day": text_or_none(data.get("day")),
            "name": text_or_none(data.get("name"))}


# Some models write non-breaking hyphens and spaces, which break copying and searching.
TYPOGRAPHY_FIXES = str.maketrans({"\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u202f": " "})


def clean_answer(text: str) -> str:
    return text.translate(TYPOGRAPHY_FIXES)


def valid_citations(text: str, chunk_count: int) -> list[int]:
    """Citation numbers in the text that point to a real chunk, without duplicates."""
    return sorted({int(n) for n in CITATION_RE.findall(text) if 1 <= int(n) <= chunk_count})


# ---------- Nodes ----------
def understand(state: ChatState) -> dict:
    question = state["question"]
    topic, filters, llm_down = None, {}, False
    try:
        reply = ask_llm(UNDERSTAND_PROMPT.format(question=question))
    except Exception:
        reply, llm_down = None, True  # the model could not be reached
    try:
        data = parse_json(reply)
        intent = data.get("intent") if data.get("intent") in INTENTS else "document"
        language = resolve_language(question, data.get("language"))
        raw_query = data.get("search_query") or ""
        # The model sometimes returns a list of keywords instead of one string.
        query = " ".join(map(str, raw_query)) if isinstance(raw_query, list) else str(raw_query)
        query = query.strip()
        filters = clean_filters(data)
        topic = data.get("topic")
    except Exception:
        # No usable reply from the model: continue with safe defaults.
        intent, language, query = "document", guess_language(question), ""
    if intent == "database" and topic not in lookups.TOPICS:
        intent = "document"
    if intent in {"document", "database"} and not query:
        query = question
    return {"intent": intent, "topic": topic or "", "filters": filters, "language": language,
            "search_query": query, "attempts": 0, "llm_down": llm_down}


def lookup_data(state: ChatState, config: RunnableConfig) -> dict:
    """Read the answer material from the database instead of the documents."""
    result = lookups.run_lookup(config["configurable"]["db"], state["topic"],
                                state.get("student") or {}, state.get("filters") or {})
    if result.needs_profile:
        return {"needs_profile": True, "chunks": []}
    if result.text is None:
        return {"chunks": []}  # nothing in the database, the documents are tried next
    chunk = RetrievedChunk(chunk_id=0, document_id=0, title=f"College database: {result.title}",
                           doc_type="database", page_number=0, text=result.text)
    return {"chunks": [chunk], "source_kind": "database"}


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
        today=f"{lookups.now_ist():%A, %d %B %Y}",
        student=describe_student(state.get("student") or {}),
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
    from_database = state.get("source_kind") == "database"
    sources, seen = [], set()
    for number in valid_citations(state["draft"], len(chunks)):
        chunk = chunks[number - 1]
        key = (chunk.document_id, chunk.title, chunk.page_number)
        if key in seen:
            continue
        seen.add(key)
        sources.append({
            "kind": "database" if chunk.doc_type == "database" else "document",
            "title": chunk.title,
            "page": None if chunk.doc_type == "database" else chunk.page_number,
            "document_id": None if chunk.doc_type == "database" else chunk.document_id,
            "chunk_id": None if chunk.doc_type == "database" else chunk.chunk_id,
        })
    return {"answer": clean_answer(state["draft"]), "sources": sources,
            "route": "database" if from_database else "rag"}


def _fixed_reply(replies: dict, route: str):
    def node(state: ChatState) -> dict:
        return {"answer": replies[state["language"]], "sources": [], "route": route}
    return node


fallback = _fixed_reply(FALLBACK_REPLIES, "fallback")
smalltalk = _fixed_reply(GREETING_REPLIES, "greeting")
out_of_scope = _fixed_reply(OUT_OF_SCOPE_REPLIES, "other")
unavailable = _fixed_reply(ERROR_REPLIES, "error")
ask_profile = _fixed_reply(PROFILE_REPLIES, "profile")


# ---------- Routers ----------
def route_after_understand(state: ChatState) -> str:
    return {"document": "retrieve", "database": "lookup",
            "greeting": "smalltalk"}.get(state["intent"], "out_of_scope")


def route_after_lookup(state: ChatState) -> str:
    if state.get("needs_profile"):
        return "ask_profile"
    return "generate" if state["chunks"] else "retrieve"  # no rows: try the documents


def route_after_retrieve(state: ChatState) -> str:
    if state["chunks"]:
        return "generate"
    # With the model down, "not found" would be misleading: the question was never understood.
    return "unavailable" if state.get("llm_down") else "fallback"


def can_retry(state: ChatState) -> bool:
    # Database rows do not change on a second look, so only document answers are retried.
    if state.get("source_kind") == "database":
        return False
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