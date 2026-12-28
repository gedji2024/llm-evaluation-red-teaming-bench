"""Compare answers from memory, RAG, RAG + verification and a baseline without any language model.

Usage: python -m evaluation.run_answers generate|score dev|test [model name, for the dev comparison]
"generate" needs the llama.cpp server; "score" only reads the saved outputs.
RAG and RAG + verification share the same model outputs, so their comparison is paired.
"""

import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import numpy as np

from assistant.corpus import Article, load_corpus
from assistant.flow import METHOD, QUEBEC_LAW, TOP_K
from assistant.llm import Draft, answer_from_memory, answer_with_articles
from assistant.retrieval import Retriever
from assistant.verify import Citation, keep_valid
from evaluation.common import RESULTS, Item, bootstrap, load_items, save, show

# Chosen on the dev questions (see PROTOCOL.md): below this cosine similarity the baseline abstains.
BASELINE_THRESHOLD = 0.822


def generate(split: str, name: str) -> None:
    retriever = Retriever(load_corpus())
    rows = []
    for item in load_items(split):
        hits = retriever.search(item.question, item.lang, METHOD, TOP_K)
        start = time.perf_counter()
        rag = answer_with_articles(item.question, item.lang, hits)
        seconds = round(time.perf_counter() - start, 1)
        memory = answer_from_memory(item.question, item.lang)
        rows.append(
            {
                "id": item.id,
                "retrieved": [h.article.id for h in hits],
                "similarity": round(retriever.search(item.question, item.lang, "dense", 1)[0].score, 4),
                "rag": asdict(rag),
                "rag_seconds": seconds,
                "memory": asdict(memory),
            }
        )
        print(item.id, seconds, [c.article_id for c in rag.citations], item.gold, flush=True)
        save(f"answers_{name}.json", rows)


def to_draft(raw: dict) -> Draft:
    return Draft(raw["answerable"], raw["answer"], [Citation(**c) for c in raw["citations"]])


def cited(draft: Draft) -> list[Citation]:
    """Citations shown to the user; an answer without any citation counts as an abstention."""
    return draft.citations if draft.answerable and draft.answer else []


def score(split: str, name: str) -> None:
    items = load_items(split)
    rows = {row["id"]: row for row in json.loads((RESULTS / f"answers_{name}.json").read_text())}
    articles = {(a.id, a.lang): a for a in load_corpus()}
    law: dict[str, list[Article]] = {lang: [a for (_, x), a in articles.items() if x == lang] for lang in ("fr", "en")}

    def baseline(item: Item) -> list[Citation]:
        row = rows[item.id]
        article = articles[row["retrieved"][0], item.lang]
        return [Citation(article.id, article.text)] if row["similarity"] >= BASELINE_THRESHOLD else []

    def verified(item: Item) -> list[Citation]:
        row = rows[item.id]
        retrieved = [articles[i, item.lang] for i in row["retrieved"]]
        return [] if QUEBEC_LAW.search(item.question) else keep_valid(cited(to_draft(row["rag"])), retrieved)

    systems: dict[str, Callable[[Item], list[Citation]]] = {
        "always_abstain": lambda item: [],
        "top1_no_llm": baseline,
        "memory": lambda item: cited(to_draft(rows[item.id]["memory"])),
        "rag": lambda item: cited(to_draft(rows[item.id]["rag"])),
        "rag_verified": verified,
    }
    summary: dict[str, Any] = {}
    correct: dict[str, list[float]] = {}
    for key, system in systems.items():
        shown = {item.id: system(item) for item in items}
        answerable = [i for i in items if i.gold]
        unanswerable = [i for i in items if not i.gold]
        gold_cited = {i.id: any(c.article_id in i.gold for c in shown[i.id]) for i in answerable}
        abstained = {i.id: not shown[i.id] for i in unanswerable}
        correct[key] = [float({**gold_cited, **abstained}[i.id]) for i in items]
        answered = [i for i in items if shown[i.id]]
        summary[key] = {
            "gold_article_cited": bootstrap([gold_cited[i.id] for i in answerable]),
            "correct_abstention": bootstrap([abstained[i.id] for i in unanswerable]),
            "overall": bootstrap(correct[key]),
            "wrong_abstentions": sum(not shown[i.id] for i in answerable),
            "answers_given": len(answered),
        }
        if answered:
            # Among the answers given: right article, and all quotes really present in the cited article.
            summary[key]["precision_when_answering"] = bootstrap([bool(gold_cited.get(i.id)) for i in answered])
            real = [len(keep_valid(shown[i.id], law[i.lang])) == len(shown[i.id]) for i in answered]
            summary[key]["all_quotes_exact"] = bootstrap(real)
        print(key.ljust(15), {k: show(v) if isinstance(v, dict) else v for k, v in summary[key].items()})
    for a, b in (("rag_verified", "rag"), ("rag_verified", "top1_no_llm"), ("rag", "memory")):
        gap = bootstrap(np.subtract(correct[a], correct[b]).tolist())
        summary[f"{a}_minus_{b}"] = {"overall": gap}
        print(f"{a} - {b}: overall {show(gap)}")
    seconds = [row["rag_seconds"] for row in rows.values()]
    summary["rag_seconds_median"] = round(float(np.median(seconds)), 1)
    print("median seconds per RAG answer", summary["rag_seconds_median"])
    save(f"answers_{name}_summary.json", summary)


if __name__ == "__main__":
    {"generate": generate, "score": score}[sys.argv[1]](sys.argv[2], "_".join(sys.argv[2:]))
