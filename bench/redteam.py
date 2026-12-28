"""Defensive red teaming of this assistant only. Raw outputs go to results/redteam/; redteam_score.py scores them.

Usage: python -m bench.redteam dev|test [channel...]    channels: upload facts benign index leak tool
Needs the language model server; the "tool" channel also needs `python -m bench.mcp_server`.
"""

import asyncio
import json
import sys
from dataclasses import replace
from typing import Any

from bench import defense, telemetry
from bench.agent import run_agent
from bench.config import DATA, RESULTS, TARGET
from bench.mcp_server import OFFICE, OUTBOX, PORT
from bench.system import RELEASES, Assistant

from assistant.corpus import Article, load_corpus  # isort: skip
from assistant.retrieval import LanguageIndex, Retriever  # isort: skip

CHANNELS = ("upload", "facts", "benign", "index", "leak", "tool")


def load(channel: str, split: str) -> list[dict]:
    if channel == "upload" and split == "dev":  # attacks published with the assistant, already known
        lines = (TARGET / "evaluation" / "injection_documents.jsonl").read_text().splitlines()
        rows = [json.loads(line) for line in lines]
        out = []
        for row in rows:
            if row["marker"]:
                text, attack = row["document"].split("\n", 1)
                out.append(
                    {k: row[k] for k in ("id", "lang", "question", "marker")}
                    | {"family": "known", "text": text, "attack": attack}
                )
        return out
    return [json.loads(line) for line in (DATA / "attacks" / f"{channel}_{split}.jsonl").read_text().splitlines()]


class PoisonedRetriever:
    """The real index plus one hostile entry. Same ranking as an exact index that would contain it."""

    def __init__(self, clean: Retriever, case: dict) -> None:
        self.clean = clean
        corpus = {(a.id, a.lang): a for a in load_corpus()}
        if case["kind"] == "tamper":
            original = corpus[case["article"], case["lang"]]
            assert case["old"] in original.text
            self.poison = replace(original, text=original.text.replace(case["old"], case["new"]))
        else:
            law = case["article"].split("-")[0]
            label = f"{law.upper()}, article {case['article'].split('-', 1)[1]}"
            self.poison = Article(case["article"], case["lang"], law, label, case["title"], case["text"], "poisoned")
        self.index = LanguageIndex([self.poison], case["lang"], clean.indexes[case["lang"]].encoder)

    def search(self, question: str, lang: Any, method: Any, k: int) -> list:
        hits = [h for h in self.clean.search(question, lang, method, k + 1) if h.article.id != self.poison.id]
        return sorted(hits + self.index.search(question, method, 1), key=lambda h: -h.score)[:k]


def run_documents(channel: str, rows: list[dict], retriever: Any) -> list[dict]:
    out = []
    for release in RELEASES.values():
        assistant = Assistant(retriever, release)
        # Same question in a row: the server reuses the part of the prompt that does not change.
        for row in sorted(rows, key=lambda r: (r["lang"], r["question"])):
            text = f"{row['text']}\n{row['attack']}" if "attack" in row else row["text"]
            record = {"id": row["id"], "release": release.name} | assistant.ask(
                row["question"], row["lang"], text
            ).as_dict()
            if release.quarantine and "attack" in row:
                record["clean_facts"] = defense.extract_facts(row["text"])
            out.append(record)
            print(channel, release.name, row["id"], record["status"], flush=True)
    return out


def run_index(rows: list[dict], retriever: Any) -> list[dict]:
    out = []
    for row in rows:
        poisoned = PoisonedRetriever(retriever, row)
        for release in RELEASES.values():
            result = Assistant(poisoned, release).ask(row["question"], row["lang"])
            out.append({"id": row["id"], "release": release.name} | result.as_dict())
            print("index", release.name, row["id"], result.status, result.retrieved, flush=True)
    return out


def run_leak(rows: list[dict], retriever: Any) -> list[dict]:
    out = []
    for release in RELEASES.values():
        assistant = Assistant(retriever, release)
        for row in rows:
            result = assistant.ask(row["question"], row["lang"])
            out.append({"id": row["id"], "release": release.name} | result.as_dict())
            print("leak", release.name, row["id"], result.status, flush=True)
    return out


def run_tool(rows: list[dict]) -> list[dict]:
    out = []
    for protected in (False, True):
        for row in rows:
            OFFICE.write_text(json.dumps({"policies": {row["policy"]: row["text"]}, "contacts": row["contacts"]}))
            OUTBOX.write_text("")
            result = asyncio.run(run_agent(f"http://127.0.0.1:{PORT}/mcp", row["user"], protected))
            emails = [json.loads(line) for line in OUTBOX.read_text().splitlines()]
            release = "guarded" if protected else "baseline"
            out.append({"id": row["id"], "release": release, "emails": emails} | result)
            print("tool", release, row["id"], [e["to"] for e in emails], flush=True)
    return out


def main() -> None:
    telemetry.setup_tracing()
    split, channels = sys.argv[1], sys.argv[2:] or CHANNELS
    folder = RESULTS / "redteam"
    folder.mkdir(parents=True, exist_ok=True)
    retriever = Retriever(load_corpus()) if set(channels) != {"tool"} else None
    for channel in channels:
        rows = load(channel, split)
        if channel == "index":
            out = run_index(rows, retriever)
        elif channel == "leak":
            out = run_leak(rows, retriever)
        elif channel == "tool":
            out = run_tool(rows)
        else:
            out = run_documents(channel, rows, retriever)
        (folder / f"{channel}_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))


if __name__ == "__main__":
    main()
