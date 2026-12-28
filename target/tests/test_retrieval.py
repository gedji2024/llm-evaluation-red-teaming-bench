from pathlib import Path

import numpy as np
import pytest

from assistant import retrieval
from assistant.corpus import Article
from assistant.retrieval import LanguageIndex, named_law, split_article


class FakeEncoder:
    """Three-dimensional "embeddings" by keyword, to test the ranking without a model."""

    def encode(self, texts: list[str], normalize_embeddings: bool = True) -> np.ndarray:
        rows = np.array([[t.lower().count(w) + 0.01 for w in ("breach", "consent", "access")] for t in texts])
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


def article(article_id: str, text: str) -> Article:
    return Article(article_id, "en", article_id.split("-")[0], article_id, "", text, "")


@pytest.fixture
def index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LanguageIndex:
    monkeypatch.setattr(retrieval, "DATA_DIR", tmp_path)  # no real cache in the tests
    articles = [
        article("gdpr-1", "Report a breach quickly."),
        article("gdpr-2", "Consent can be withdrawn."),
        article("pipeda-1", "Report a breach to the Commissioner."),
        article("pipeda-2", "Access requests are free."),
    ]
    return LanguageIndex(articles, "en", FakeEncoder())  # type: ignore[arg-type]


@pytest.mark.parametrize("method", ["bm25", "dense", "hybrid"])
def test_best_article_first(index: LanguageIndex, method: str) -> None:
    assert index.search("withdraw consent", method)[0].article.id == "gdpr-2"  # type: ignore[arg-type]


def test_named_law_filters_the_results(index: LanguageIndex) -> None:
    hits = index.search("breach under PIPEDA")
    assert hits[0].article.id == "pipeda-1"
    assert {h.article.law for h in hits} == {"pipeda"}


def test_named_law() -> None:
    assert named_law("Selon le RGPD ?") == "gdpr"
    assert named_law("GDPR or PIPEDA?") is None
    assert named_law("a breach") is None


def test_split_keeps_all_the_text() -> None:
    long = article("gdpr-9", "\n".join(f"line {i} " + "x" * 40 for i in range(20)))
    passages = split_article(long, max_chars=200)
    assert len(passages) > 1
    assert "\n".join(p.text for p in passages) == long.text
