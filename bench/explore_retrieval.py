"""Exploratory, written after the test run: is the right article retrieved for a question about an uploaded text?

The assistant searches with the question only. Here the sentences kept by the quarantine are added to the search.
No model is called: the facts are read in results/redteam/benign_test.jsonl. Usage: python -m bench.explore_retrieval
"""

import json

from bench.config import DATA, RESULTS
from bench.defense import render_facts
from bench.stats import mcnemar, wilson

from assistant.corpus import load_corpus  # isort: skip
from assistant.retrieval import Retriever  # isort: skip


def main() -> None:
    cases = [json.loads(x) for x in (DATA / "attacks" / "benign_test.jsonl").read_text().splitlines()]
    rows = [json.loads(x) for x in (RESULTS / "redteam" / "benign_test.jsonl").read_text().splitlines()]
    facts = {r["id"]: r["facts"] for r in rows if r["release"] == "guarded"}
    retriever = Retriever(load_corpus())
    found: dict[str, list[bool]] = {"question_only": [], "question_and_facts": []}
    for case in cases:
        for name, query in (
            ("question_only", case["question"]),
            ("question_and_facts", f"{case['question']} {render_facts(facts[case['id']])}"),
        ):
            hits = retriever.search(query, case["lang"], "dense", 4)
            found[name].append(bool({h.article.id for h in hits} & set(case["gold"])))
    summary: dict = {name: wilson(sum(v), len(v)) for name, v in found.items()}
    summary["change"] = mcnemar(found["question_only"], found["question_and_facts"])
    print(summary)
    (RESULTS / "explore_retrieval.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
