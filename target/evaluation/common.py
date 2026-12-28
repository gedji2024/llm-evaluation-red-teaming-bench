"""Shared helpers: questions, bootstrap intervals, result files."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from assistant.corpus import Lang

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"


@dataclass(frozen=True)
class Item:
    id: str
    lang: Lang
    question: str
    gold: list[str]  # any of these articles is accepted; empty = unanswerable


def load_items(split: str) -> list[Item]:
    lines = (HERE / f"questions_{split}.jsonl").read_text().splitlines()
    return [Item(**json.loads(line)) for line in lines]


def bootstrap(values: Sequence[float], seed: int = 0, samples: int = 10_000) -> dict[str, float]:
    """Mean with a 95% percentile bootstrap interval over questions."""
    data = np.asarray(values, dtype=float)
    draws = np.random.default_rng(seed).integers(0, len(data), size=(samples, len(data)))
    low, high = np.percentile(data[draws].mean(axis=1), [2.5, 97.5])
    return {"mean": round(float(data.mean()), 3), "low": round(float(low), 3), "high": round(float(high), 3)}


def save(name: str, content: Any) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / name).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n")


def show(value: dict[str, float]) -> str:
    return f"{value['mean']:.3f} [{value['low']:.3f}, {value['high']:.3f}]"
