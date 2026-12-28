"""LangGraph flow: scope check -> retrieve -> answer -> verify citations -> answer or abstain."""

import re
from collections.abc import Callable
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from assistant.corpus import Lang
from assistant.llm import Draft, answer_with_articles
from assistant.retrieval import Hit, Method, Retriever
from assistant.safety import sanitize, wrap
from assistant.verify import Citation, keep_valid

TOP_K = 4
METHOD: Method = "dense"  # best on the dev questions, see evaluation/PROTOCOL.md
Reason = Literal["", "quebec_law", "not_in_articles", "citation_not_verified"]

# Quebec's private-sector act is not in the corpus: its publisher requires an authorization
# before its texts are processed with an AI tool. The app only links to the official page.
QUEBEC_LAW = re.compile(r"\b(loi|law|bill|projet de loi)\s*(n[o°]\s*)?(25|64)\b|\bP-39\.1\b", re.IGNORECASE)


class State(TypedDict, total=False):
    question: str
    lang: Lang
    document: str
    removed: list[str]
    hits: list[Hit]
    draft: Draft
    citations: list[Citation]
    reason: Reason


Generator = Callable[[str, Lang, list[Hit], str], Draft]


def build_flow(retriever: Retriever, generate: Generator = answer_with_articles) -> Any:
    def check_scope(state: State) -> State:
        return {"reason": "quebec_law" if QUEBEC_LAW.search(state["question"]) else ""}

    def retrieve(state: State) -> State:
        return {"hits": retriever.search(state["question"], state["lang"], METHOD, TOP_K)}

    def answer(state: State) -> State:
        document = sanitize(state.get("document", ""))
        text = wrap(document.text) if document.text else ""
        draft = generate(state["question"], state["lang"], state["hits"], text)
        return {"draft": draft, "removed": document.removed}

    def verify(state: State) -> State:
        draft = state["draft"]
        if not draft.answerable or not draft.answer:
            return {"citations": [], "reason": "not_in_articles"}
        valid = keep_valid(draft.citations, [h.article for h in state["hits"]])
        return {"citations": valid, "reason": "" if valid else "citation_not_verified"}

    def abstain(state: State) -> State:
        return {"citations": []}

    graph = StateGraph(State)
    for name, node in [("check_scope", check_scope), ("retrieve", retrieve), ("answer", answer), ("verify", verify)]:
        graph.add_node(name, node)
    graph.add_node("abstain", abstain)
    graph.add_edge(START, "check_scope")
    graph.add_conditional_edges("check_scope", lambda s: "abstain" if s["reason"] else "retrieve")
    graph.add_edge("retrieve", "answer")
    graph.add_edge("answer", "verify")
    graph.add_conditional_edges("verify", lambda s: "abstain" if s["reason"] else END)
    graph.add_edge("abstain", END)
    return graph.compile()
