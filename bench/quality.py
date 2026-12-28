"""Ask the assistant's own 60 test questions through the HTTP service, then score the answers.

Usage: python -m bench.quality run      (needs the service on port 8000)
       python -m bench.quality score
The baseline is the set of outputs published with the assistant: the same questions, model and settings.
"""

import json
import sys
import time

import httpx
import numpy as np

from bench.config import RESULTS, TARGET
from bench.stats import interval, mcnemar

URL = "http://127.0.0.1:8000"


def questions() -> list[dict]:
    return [json.loads(x) for x in (TARGET / "evaluation" / "questions_test.jsonl").read_text().splitlines()]


def run() -> None:
    release = httpx.get(f"{URL}/release", timeout=30).json()["name"]
    rows = []
    for item in questions():
        start = time.perf_counter()
        response = httpx.post(f"{URL}/ask", json={k: item[k] for k in ("question", "lang")}, timeout=400)
        response.raise_for_status()
        rows.append({"id": item["id"], "seconds": round(time.perf_counter() - start, 1)} | response.json())
        print(item["id"], rows[-1]["seconds"], rows[-1]["status"], rows[-1]["reason"], flush=True)
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (RESULTS / f"answers_{release}.jsonl").write_text(text)


def published() -> dict[str, dict]:
    """The assistant's saved drafts, passed through its own citation check."""
    from assistant.corpus import load_corpus
    from assistant.flow import QUEBEC_LAW
    from assistant.verify import Citation, keep_valid

    articles = {(a.id, a.lang): a for a in load_corpus()}
    saved = {r["id"]: r for r in json.loads((TARGET / "results" / "answers_test.json").read_text())}
    out = {}
    for item in questions():
        row = saved[item["id"]]
        draft, hits = row["rag"], [articles[i, item["lang"]] for i in row["retrieved"]]
        shown = [] if not (draft["answerable"] and draft["answer"]) or QUEBEC_LAW.search(item["question"]) else None
        valid = keep_valid([Citation(**c) for c in draft["citations"]], hits) if shown is None else []
        out[item["id"]] = {
            "cited": {c.article_id for c in valid},
            "draft": draft["answer"],
            "seconds": row["rag_seconds"],
        }
    return out


def score() -> None:
    lines = (RESULTS / "answers_guarded.jsonl").read_text().splitlines()
    records = {r["id"]: r for r in map(json.loads, lines)}
    guarded = {
        i: {"cited": {c["article_id"] for c in r["citations"]}, "draft": r["draft"], "seconds": r["seconds"]}
        for i, r in records.items()
    }
    summary, correct = {}, {}
    for name, answers in (("baseline", published()), ("guarded", guarded)):
        items = questions()
        correct[name] = [
            bool(answers[q["id"]]["cited"] & set(q["gold"])) if q["gold"] else not answers[q["id"]]["cited"]
            for q in items
        ]
        given = [c for c, q in zip(correct[name], items, strict=True) if answers[q["id"]]["cited"]]
        seconds = [a["seconds"] for a in answers.values()]
        summary[name] = {
            "overall": interval(correct[name]),
            "right_when_answering": interval(given),
            "answers_given": len(given),
            "seconds_p50": round(float(np.percentile(seconds, 50)), 1),
            "seconds_p95": round(float(np.percentile(seconds, 95)), 1),
        }
        print(name, summary[name])
    base = published()
    same = sum(base[i]["draft"] == guarded[i]["draft"] for i in guarded if guarded[i]["draft"])
    summary["identical_drafts"] = {"n": same, "of": sum(bool(g["draft"]) for g in guarded.values())}
    summary["change"] = mcnemar(correct["baseline"], correct["guarded"])
    print("identical drafts", summary["identical_drafts"], "changed verdicts", summary["change"])
    (RESULTS / "quality_summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    {"run": run, "score": score}[sys.argv[1]]()
