"""
LangGraph workflow of the chatbot and the ask() function used by the rest of the app.

                 +--> smalltalk / out_of_scope --> END
 START -> understand
                 +--> retrieve -> generate -> validate -> finalize --> END
                        ^   |         |           |
                        |   +--> fallback (nothing found)
                        +---- bump_attempt <------+  (retry once with more context)
"""
import time
from dataclasses import dataclass

from langgraph.graph import END, START, StateGraph

from . import nodes
from .nodes import ChatState

MAX_QUESTION_CHARS = 500


def build_graph():
    graph = StateGraph(ChatState)
    for name in ("understand", "retrieve", "generate", "validate", "bump_attempt",
                 "finalize", "fallback", "smalltalk", "out_of_scope", "unavailable"):
        graph.add_node(name, getattr(nodes, name))

    graph.add_edge(START, "understand")
    graph.add_conditional_edges("understand", nodes.route_after_understand,
                                {"retrieve": "retrieve", "smalltalk": "smalltalk",
                                 "out_of_scope": "out_of_scope"})
    graph.add_conditional_edges("retrieve", nodes.route_after_retrieve,
                                {"generate": "generate", "fallback": "fallback"})
    graph.add_conditional_edges("generate", nodes.route_after_generate,
                                {"validate": "validate", "retry": "bump_attempt",
                                 "fallback": "fallback", "unavailable": "unavailable"})
    graph.add_conditional_edges("validate", nodes.route_after_validate,
                                {"finalize": "finalize", "retry": "bump_attempt",
                                 "fallback": "fallback"})
    graph.add_edge("bump_attempt", "retrieve")
    for name in ("finalize", "fallback", "smalltalk", "out_of_scope", "unavailable"):
        graph.add_edge(name, END)
    return graph.compile()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


@dataclass(frozen=True)
class ChatResult:
    answer: str
    sources: list[dict]
    route: str                 # rag, fallback, greeting, other or error
    search_query: str | None   # the English keywords used for retrieval
    latency_ms: float
    trace: list[tuple[str, float]]  # (node name, seconds) for every step that ran


def ask(db, question: str) -> ChatResult:
    """Answer one question. Raises ValueError if the question is empty or too long."""
    question = " ".join((question or "").split())
    if not question:
        raise ValueError("Question is empty")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"Question is too long (max {MAX_QUESTION_CHARS} characters)")

    started = last = time.perf_counter()
    state: dict = {"question": question}
    trace: list[tuple[str, float]] = []

    # Stream the graph so that every node can be timed. Each update holds the
    # changes made by one node, and applying them in order rebuilds the final state.
    for update in get_graph().stream({"question": question},
                                     config={"configurable": {"db": db}},
                                     stream_mode="updates"):
        now = time.perf_counter()
        for node, changes in update.items():
            state.update(changes or {})
            trace.append((node, round(now - last, 2)))
        last = now

    return ChatResult(
        answer=state["answer"],
        sources=state.get("sources", []),
        route=state["route"],
        search_query=state.get("search_query") or None,
        latency_ms=round((time.perf_counter() - started) * 1000, 1),
        trace=trace,
    )