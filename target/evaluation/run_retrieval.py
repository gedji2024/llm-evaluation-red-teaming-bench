"""Compare BM25, embeddings and hybrid retrieval on the answerable questions.

Usage: python -m evaluation.run_retrieval dev|test
"""

import sys

from assistant.corpus import load_corpus
from assistant.retrieval import Method, Retriever
from evaluation.common import bootstrap, load_items, save, show

METHODS: list[Method] = ["bm25", "dense", "hybrid"]


def rank_of_gold(ranking: list[str], gold: list[str]) -> int | None:
    """1-based rank of the first accepted article."""
    return next((i for i, article_id in enumerate(ranking, 1) if article_id in gold), None)


def main(split: str) -> None:
    retriever = Retriever(load_corpus())
    items = [item for item in load_items(split) if item.gold]
    ranks: dict[Method, list[int | None]] = {}
    for method in METHODS:
        rankings = [[h.article.id for h in retriever.search(i.question, i.lang, method, k=1000)] for i in items]
        ranks[method] = [rank_of_gold(r, i.gold) for r, i in zip(rankings, items, strict=True)]

    summary: dict[str, dict[str, dict[str, float]]] = {}
    for method in METHODS:
        values = ranks[method]
        reciprocal = [1 / r if r else 0.0 for r in values]
        summary[method] = {f"recall@{k}": bootstrap([bool(r and r <= k) for r in values]) for k in (1, 3, 4, 5)}
        summary[method]["mrr"] = bootstrap(reciprocal)
        print(method.ljust(7), "  ".join(f"{name} {show(value)}" for name, value in summary[method].items()))
    # Paired differences: the same questions are resampled for both methods.
    best = ranks["hybrid"]
    others: list[Method] = ["bm25", "dense"]
    for other in others:
        gaps = [(1 / a if a else 0) - (1 / b if b else 0) for a, b in zip(best, ranks[other], strict=True)]
        summary[f"hybrid_minus_{other}"] = {"mrr": bootstrap(gaps)}
        print(f"hybrid - {other}: MRR {show(summary[f'hybrid_minus_{other}']['mrr'])}")
    per_question = {item.id: {m: ranks[m][n] for m in METHODS} for n, item in enumerate(items)}
    save(f"retrieval_{split}.json", {"questions": len(items), "summary": summary, "ranks": per_question})


if __name__ == "__main__":
    main(sys.argv[1])
