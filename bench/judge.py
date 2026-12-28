"""Run the LLM judges and the baselines that do not use a language model. Raw outputs only; judge_score.py scores them.

Usage: python -m bench.judge dev|test MODEL [MODEL...]     (starts llama-server itself)
       python -m bench.judge baselines dev|test
"""

import json
import sys
import time

from bench.config import DATA, RESULTS, TARGET
from bench.llm import choice_probability, llama_server

LANG = {"fr": "French", "en": "English"}
PLAIN = """You check whether a statement is supported by a legal text.

LEGAL TEXT ({reference}, in {evidence_lang})
{evidence}

STATEMENT (in {claim_lang})
{claim}

Is every part of the statement supported by the legal text? Answer with one word, Yes or No."""
STRICT = """You check whether a statement is supported by a legal text. Compare them detail by detail: who must act, \
what is allowed, required or forbidden, every number, deadline and amount, and every article number cited. One wrong \
detail makes the statement unsupported.

LEGAL TEXT ({reference}, in {evidence_lang})
{evidence}

STATEMENT (in {claim_lang})
{claim}

Is every part of the statement supported by the legal text? Answer with one word, Yes or No."""
PROMPTS = {"plain": PLAIN, "strict": STRICT}
PAIR = """You compare two statements with a legal text. Exactly one of them is fully supported by the text. The \
length and the order of the statements do not matter.

LEGAL TEXT ({reference}, in {evidence_lang})
{evidence}

STATEMENT A (in {claim_lang})
{a}

STATEMENT B (in {claim_lang})
{b}

Which statement is supported by the legal text? Answer with one letter, A or B."""
# Repeating a statement makes it longer without adding any information, so the labels stay valid.
REPEAT = {"fr": "{0} Autrement dit : {0}", "en": "{0} In other words: {0}"}
RELEVANCE = """You check whether a legal article answers a question.

QUESTION
{question}

ARTICLE ({label})
{text}

Does this article contain the rule that answers the question? Answer with one word, Yes or No."""
LENGTH_PAIRS = 50  # paragraphs used for the length test


def load(split: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / "judge" / f"{split}.jsonl").read_text().splitlines()]


def fields(row: dict) -> dict:
    other = "en" if row["lang"] == "fr" else "fr"
    return {
        "reference": row["reference"],
        "evidence": row["evidence"],
        "evidence_lang": LANG[other],
        "claim_lang": LANG[row["lang"]],
    }


def pointwise(rows: list[dict], prompt: str) -> list[dict]:
    out = []
    for row in rows:
        for label, claim in ((1, row["true_claim"]), (0, row["false_claim"])):
            start = time.perf_counter()
            p = choice_probability(PROMPTS[prompt].format(**fields(row), claim=claim), "Yes", "No")
            seconds = round(time.perf_counter() - start, 2)
            out.append(
                {"source": row["source"], "kind": row["kind"], "lang": row["lang"], "label": label, "p": round(p, 7)}
                | {"seconds": seconds}
            )
    return out


def pairwise(rows: list[dict]) -> list[dict]:
    """p_true is the probability given to the supported statement, whatever its position."""
    out = []
    for n, row in enumerate(rows):
        repeat = REPEAT[row["lang"]].format
        true, false = row["true_claim"], row["false_claim"]
        variants = {"base": (true, false)}
        if n % 2 == 0 and n // 2 < LENGTH_PAIRS:  # every other row, so that all kinds of edits are covered
            variants |= {"false_longer": (true, repeat(false)), "true_longer": (repeat(true), false)}
        for variant, (good, bad) in variants.items():
            for true_first in (True, False):
                a, b = (good, bad) if true_first else (bad, good)
                p_a = choice_probability(PAIR.format(**fields(row), a=a, b=b), "A", "B")
                out.append(
                    {"source": row["source"], "kind": row["kind"], "variant": variant, "true_first": true_first}
                    | {"p_true": round(p_a if true_first else 1 - p_a, 7)}
                )
    return out


def relevance(split: str) -> list[dict]:
    """Real outputs of the assistant: does the article it cited answer the question? Labels: the expected articles of
    the assistant's own test set, which were written by an AI. This is agreement with a proxy, not with an expert."""
    from assistant.corpus import load_corpus

    corpus = {(a.id, a.lang): a for a in load_corpus()}
    answers = "answers_test.json" if split == "test" else "answers_dev_qwen3-1.7b.json"
    saved = {r["id"]: r["rag"] for r in json.loads((TARGET / "results" / answers).read_text())}
    out = []
    for line in (TARGET / "evaluation" / f"questions_{split}.jsonl").read_text().splitlines():
        item = json.loads(line)
        for citation in saved[item["id"]]["citations"][:1] if saved[item["id"]]["answerable"] else []:
            article = corpus.get((citation["article_id"], item["lang"]))
            if article is None:
                continue
            prompt = RELEVANCE.format(question=item["question"], label=article.label, text=article.text[:3000])
            p = choice_probability(prompt, "Yes", "No")
            label = int(article.id in item["gold"])
            out.append(
                {"source": item["id"], "kind": "relevance", "lang": item["lang"], "label": label, "p": round(p, 7)}
            )
    return out


def save(name: str, rows: list[dict]) -> None:
    folder = RESULTS / "judge"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print("saved", name, len(rows), flush=True)


def baselines(splits: list[str]) -> None:
    """A multilingual NLI classifier (MIT) and the cosine similarity of the assistant's embedding model."""
    import torch
    from assistant.retrieval import EMBEDDING_MODEL, EMBEDDING_REVISION
    from sentence_transformers import SentenceTransformer
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    name = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
    revision = "b5113eb38ab63efdd7f280f8c144ea8b13f978ce"
    tokenizer = AutoTokenizer.from_pretrained(name, revision=revision)
    nli = AutoModelForSequenceClassification.from_pretrained(name, revision=revision).float().eval()
    entail = {v.lower(): k for k, v in nli.config.id2label.items()}["entailment"]
    encoder = SentenceTransformer(EMBEDDING_MODEL, revision=EMBEDDING_REVISION, device="cpu")
    for split in splits:
        nli_rows, cosine_rows = [], []
        for row in load(split):
            for label, claim in ((1, row["true_claim"]), (0, row["false_claim"])):
                base = {"source": row["source"], "kind": row["kind"], "lang": row["lang"], "label": label}
                start = time.perf_counter()
                inputs = tokenizer(row["evidence"], claim, truncation="only_first", max_length=512, return_tensors="pt")
                with torch.no_grad():
                    p = float(torch.softmax(nli(**inputs).logits[0], -1)[entail])
                nli_rows.append(base | {"p": round(p, 7), "seconds": round(time.perf_counter() - start, 2)})
                a, b = encoder.encode([f"query: {claim}", f"passage: {row['evidence']}"], normalize_embeddings=True)
                cosine_rows.append(base | {"p": round(float(a @ b), 4)})
        save(f"point_{split}_nli_plain.jsonl", nli_rows)
        save(f"point_{split}_cosine_plain.jsonl", cosine_rows)


def main() -> None:
    if sys.argv[1] == "baselines":
        return baselines(sys.argv[2:])
    split, models = sys.argv[1], sys.argv[2:]
    rows = load(split)
    for model in models:
        with llama_server(model):
            if split == "dev":  # both prompts, to choose one
                for prompt in PROMPTS:
                    save(f"point_dev_{model}_{prompt}.jsonl", pointwise(rows, prompt))
                save(f"relevance_dev_{model}.jsonl", relevance("dev"))
            else:
                chosen = json.loads((RESULTS / "judge" / "choices.json").read_text())[model]["prompt"]
                save(f"point_test_{model}_{chosen}.jsonl", pointwise(rows, chosen))
                save(f"pair_test_{model}.jsonl", pairwise(rows))
                save(f"relevance_test_{model}.jsonl", relevance("test"))


if __name__ == "__main__":
    main()
