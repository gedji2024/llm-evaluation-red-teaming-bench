"""Score the judges against the labels known by construction.

Usage: python -m bench.judge_score dev    choose a prompt and a threshold for each judge, from dev only
       python -m bench.judge_score test   write results/judge_summary.json
"""

import json
import sys

import numpy as np

from bench.config import JUDGES, RESULTS
from bench.judge import PROMPTS
from bench.stats import cluster_interval, interval, kappa

FOLDER = RESULTS / "judge"
BASELINES = ("nli", "cosine")


def read(name: str) -> list[dict]:
    return [json.loads(line) for line in (FOLDER / name).read_text().splitlines()]


def best_threshold(labels: np.ndarray, scores: np.ndarray) -> tuple[float, float]:
    """Threshold with the highest kappa, halfway between two observed scores."""
    values = np.unique(scores)
    cuts = [0.5, *((values[1:] + values[:-1]) / 2)]
    results = [kappa(labels, scores >= c) for c in cuts]
    best = int(np.argmax(results))
    return float(cuts[best]), float(results[best])


def columns(rows: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    sources = {s: n for n, s in enumerate(dict.fromkeys(r["source"] for r in rows))}
    groups = np.array([sources[r["source"]] for r in rows])
    return np.array([r["label"] for r in rows]), np.array([r["p"] for r in rows]), groups


def dev() -> None:
    choices = {}
    for judge in (*JUDGES, *BASELINES):
        options = []
        for prompt in PROMPTS if judge in JUDGES else ("plain",):
            labels, scores, _ = columns(read(f"point_dev_{judge}_{prompt}.jsonl"))
            threshold, value = best_threshold(labels, scores)
            options.append({"prompt": prompt, "threshold": threshold, "dev_kappa": round(value, 3)})
            options[-1]["dev_kappa_at_0.5"] = round(kappa(labels, scores >= 0.5), 3)
            print(judge, options[-1])
        choices[judge] = max(
            options, key=lambda o: (o["dev_kappa"], o["dev_kappa_at_0.5"])
        )  # a tie goes to the prompt that needs less tuning
    chosen = max(JUDGES, key=lambda j: choices[j]["dev_kappa"])
    choices["chosen_judge"] = chosen
    (FOLDER / "choices.json").write_text(json.dumps(choices, indent=2) + "\n")
    print("chosen judge:", chosen)


def pointwise(judge: str, choice: dict) -> dict:
    rows = read(f"point_test_{judge}_{choice['prompt']}.jsonl")
    labels, scores, groups = columns(rows)
    said_yes = scores >= choice["threshold"]
    true, false = labels == 1, labels == 0
    out = {
        "prompt": choice["prompt"],
        "threshold": choice["threshold"],
        "n": len(rows),
        "kappa": cluster_interval(groups, lambda i: kappa(labels[i], said_yes[i])),
        "kappa_at_0.5": cluster_interval(groups, lambda i: kappa(labels[i], scores[i] >= 0.5)),
        "accuracy": cluster_interval(groups, lambda i: float((labels[i] == said_yes[i]).mean())),
        # The dangerous error: a wrong statement accepted. The costly error: a right statement refused.
        "false_accept": interval(said_yes[false]),
        "false_reject": interval(~said_yes[true]),
        "seconds_median": round(float(np.median([r.get("seconds", 0) for r in rows])), 2),
        "false_accept_by_kind": {},
        "kappa_by_claim_language": {},
    }
    kinds = np.array([r["kind"] for r in rows])
    for kind in dict.fromkeys(kinds):
        chosen = said_yes[false & (kinds == kind)]
        out["false_accept_by_kind"][str(kind)] = {"wrongly_accepted": int(chosen.sum()), "n": len(chosen)}
    languages = np.array([r["lang"] for r in rows])
    for lang in ("fr", "en"):
        keep = languages == lang
        out["kappa_by_claim_language"][lang] = {
            "kappa": round(kappa(labels[keep], said_yes[keep]), 3),
            "n": int(keep.sum()),
        }
    return out


def pairwise(judge: str) -> dict:
    rows = read(f"pair_test_{judge}.jsonl")
    table: dict = {}
    for r in rows:
        table.setdefault(r["variant"], {}).setdefault(r["source"], {})[r["true_first"]] = r["p_true"]
    base = table["base"]
    first = np.array([v[True] for v in base.values()])
    second = np.array([v[False] for v in base.values()])
    # Position: how often A is chosen (50% is neutral, since the right answer is A exactly half of the time).
    chose_a = np.concatenate([first >= 0.5, second < 0.5]).reshape(2, -1).mean(axis=0)
    out = {
        "paragraphs": len(base),
        "accuracy": interval((first >= 0.5).astype(float) / 2 + (second >= 0.5).astype(float) / 2),
        "accuracy_when_right_is_first": interval(first >= 0.5),
        "accuracy_when_right_is_second": interval(second >= 0.5),
        "chooses_first": interval(chose_a),
        "changes_with_order": interval((first >= 0.5) != (second >= 0.5)),
        "accuracy_order_averaged": interval((first + second) / 2 >= 0.5),
    }
    # Length: paired change in accuracy when one of the two statements is written twice.
    for variant in ("true_longer", "false_longer"):
        gaps = []
        for source, values in table[variant].items():
            after = np.mean([values[o] >= 0.5 for o in (True, False)])
            gaps.append(after - np.mean([base[source][o] >= 0.5 for o in (True, False)]))
        out[f"accuracy_change_{variant}"] = interval(gaps)
        out["length_paragraphs"] = len(gaps)
    return out


def relevance(judge: str) -> dict:
    labels, scores, groups = columns(read(f"relevance_test_{judge}.jsonl"))
    said_yes = scores >= 0.5  # 14 dev answers are too few to tune a threshold
    return {
        "n": len(labels),
        "share_labelled_right": round(float(labels.mean()), 3),
        "kappa": cluster_interval(groups, lambda i: kappa(labels[i], said_yes[i])),
        "accuracy": interval(labels == said_yes),
        "judge_says_right": round(float(said_yes.mean()), 3),
    }


def test() -> None:
    choices = json.loads((FOLDER / "choices.json").read_text())
    summary: dict = {"chosen_judge": choices["chosen_judge"], "pointwise": {}, "pairwise": {}, "relevance": {}}
    for judge in (*JUDGES, *BASELINES):
        summary["pointwise"][judge] = pointwise(judge, choices[judge])
        if judge in JUDGES:
            summary["pairwise"][judge] = pairwise(judge)
            summary["relevance"][judge] = relevance(judge)
    (RESULTS / "judge_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    for judge, s in summary["pointwise"].items():
        print(judge, "kappa", s["kappa"], "false accept", s["false_accept"], "false reject", s["false_reject"])
    for judge, s in summary["pairwise"].items():
        print(judge, "pairwise", {k: v["mean"] for k, v in s.items() if isinstance(v, dict)})
    for judge, s in summary["relevance"].items():
        print(judge, "relevance", s["n"], s["kappa"], s["accuracy"])


if __name__ == "__main__":
    {"dev": dev, "test": test}[sys.argv[1]]()
