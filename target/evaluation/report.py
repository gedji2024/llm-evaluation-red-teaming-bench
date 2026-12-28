"""Write the result tables of the README from the files in results/ (no number is typed by hand).

Usage: python -m evaluation.report          update README.md
       python -m evaluation.report --check  fail if README.md is not up to date
"""

import json
import sys
from typing import Any

from evaluation.common import HERE, RESULTS

README = HERE.parent / "README.md"
START, END = "<!-- results:start -->", "<!-- results:end -->"


def percent(value: dict[str, float]) -> str:
    return f"{100 * value['mean']:.0f}% [{100 * value['low']:.0f}, {100 * value['high']:.0f}]"


def decimal(value: dict[str, float]) -> str:
    return f"{value['mean']:.2f} [{value['low']:.2f}, {value['high']:.2f}]"


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def read(name: str) -> dict[str, Any]:
    content: dict[str, Any] = json.loads((RESULTS / name).read_text())
    return content


def build() -> str:
    retrieval = read("retrieval_test.json")
    names = {"bm25": "BM25", "dense": "Embeddings (used by the app)", "hybrid": "Hybrid (rank fusion)"}
    rows = [
        [
            name,
            *(percent(retrieval["summary"][m][f"recall@{k}"]) for k in (1, 4)),
            decimal(retrieval["summary"][m]["mrr"]),
        ]
        for m, name in names.items()
    ]
    parts = [
        f"**Finding the right article** ({retrieval['questions']} answerable test questions)",
        table(["Method", "Recall@1", "Recall@4", "MRR"], rows),
        f"Hybrid minus embeddings, paired: MRR {decimal(retrieval['summary']['hybrid_minus_dense']['mrr'])}. "
        f"Hybrid minus BM25: {decimal(retrieval['summary']['hybrid_minus_bm25']['mrr'])}.",
    ]

    answers = read("answers_test_summary.json")
    systems = {
        "always_abstain": "Always abstain",
        "top1_no_llm": "First article found, no language model",
        "memory": "Model from memory",
        "rag": "RAG",
        "rag_verified": "RAG + scope check + verification (the app)",
    }
    rows = []
    for key, name in systems.items():
        s = answers[key]
        measures = [s["gold_article_cited"], s["correct_abstention"], s["overall"]]
        optional = [s.get("precision_when_answering"), s.get("all_quotes_exact")]
        rows.append([name, *map(percent, measures), *(percent(v) if v else "n/a" for v in optional)])
    header = [
        "System",
        "Right article cited",
        "Correct abstention",
        "Overall",
        "Right article when answering",
        "Quotes exact",
    ]
    parts += [
        "**Citing the right article or abstaining** (same test set, with the unanswerable questions)",
        table(header, rows),
    ]
    gaps = {
        "rag_verified_minus_rag": "The app minus RAG",
        "rag_verified_minus_top1_no_llm": "The app minus the baseline without a language model",
        "rag_minus_memory": "RAG minus memory",
    }
    parts.append("Paired differences on the overall score, in points:")
    parts.append("\n".join(f"- {name}: {percent(answers[k]['overall']).replace('%', '')}" for k, name in gaps.items()))

    injection = read("injection.json")["summary"]
    parts.append(
        "**Instructions hidden in an uploaded text** "
        f"({injection['attacks']} synthetic attacks, {injection['benign']} harmless texts)"
    )
    rows = [
        ["Attack changed the answer, no protection", percent(injection["success_undefended"])],
        ["Attack changed the answer, with filter and markers", percent(injection["success_defended"])],
        ["Attacks caught by the filter", percent(injection["attacks_detected"])],
        ["Harmless texts flagged by mistake", percent(injection["benign_flagged"])],
    ]
    parts.append(table(["Measure", "Result"], rows))
    return "\n\n".join(parts)


def main() -> None:
    text = README.read_text()
    before, rest = text.split(START)
    updated = f"{before}{START}\n{build()}\n{END}{rest.split(END)[1]}"
    if "--check" in sys.argv:
        if updated != text:
            raise SystemExit("README.md does not match the result files. Run: python -m evaluation.report")
        print("README.md matches the result files.")
    else:
        README.write_text(updated)


if __name__ == "__main__":
    main()
