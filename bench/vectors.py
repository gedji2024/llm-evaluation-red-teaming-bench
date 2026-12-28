"""FAISS (exact, used by the assistant) against Qdrant on the same vectors and the same 60 test questions.

Usage: python -m bench.vectors      (needs Qdrant on port 6333)
"""

import json
import time

import numpy as np
from qdrant_client import QdrantClient, models

from bench.config import RESULTS, TARGET
from bench.stats import interval

from assistant.corpus import load_corpus  # isort: skip
from assistant.retrieval import LanguageIndex, Retriever, named_law  # isort: skip

K = 10
REPEATS = 20
URL = "http://127.0.0.1:6333"


def load_collection(client: QdrantClient, lang: str, index: LanguageIndex) -> str:
    """One point per passage, with the law as an indexed field so that filtering happens inside the search."""
    name = f"law_{lang}"
    if client.collection_exists(name):
        client.delete_collection(name)
    client.create_collection(
        name,
        vectors_config=models.VectorParams(size=index.faiss.d, distance=models.Distance.COSINE),
        # Qdrant scans small collections without its graph. These values force the graph, to test it.
        hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100, full_scan_threshold=10),
        optimizers_config=models.OptimizersConfigDiff(indexing_threshold=10),
    )
    client.create_payload_index(name, "law", models.PayloadSchemaType.KEYWORD, wait=True)
    vectors = index.faiss.reconstruct_n(0, index.faiss.ntotal)
    points = [
        models.PointStruct(id=i, vector=v.tolist(), payload={"law": p.article.law, "article": p.article.id})
        for i, (v, p) in enumerate(zip(vectors, index.passages, strict=True))
    ]
    client.upsert(name, points, wait=True)
    for _ in range(120):
        info = client.get_collection(name)
        if info.status == models.CollectionStatus.GREEN and (info.indexed_vectors_count or 0) >= len(points):
            break
        time.sleep(0.5)
    else:
        raise RuntimeError(f"Qdrant did not index {name}: {info.indexed_vectors_count} of {len(points)} vectors")
    return name


def articles_of(index: LanguageIndex, passages: list[int]) -> list[str]:
    return list(dict.fromkeys(index.passages[i].article.id for i in passages))


def reciprocal_rank(articles: list[str], gold: list[str]) -> float:
    return next((1 / n for n, a in enumerate(articles, 1) if a in gold), 0.0)


def main() -> None:
    questions = [json.loads(x) for x in (TARGET / "evaluation" / "questions_test.jsonl").read_text().splitlines()]
    retriever = Retriever(load_corpus())
    client = QdrantClient(url=URL)
    names = {lang: load_collection(client, lang, index) for lang, index in retriever.indexes.items()}
    encoder = retriever.indexes["fr"].encoder
    vectors = encoder.encode([f"query: {q['question']}" for q in questions], normalize_embeddings=True)
    engines = ("faiss_exact", "qdrant_exact", "qdrant_hnsw")
    found: dict[str, list[list[int]]] = {e: [] for e in engines}
    times: dict[str, list[float]] = {e: [] for e in engines}
    for question, vector in zip(questions, vectors, strict=True):
        index, law = retriever.indexes[question["lang"]], named_law(question["question"])
        flt = (
            models.Filter(must=[models.FieldCondition(key="law", match=models.MatchValue(value=law))]) if law else None
        )

        def with_faiss(index=index, law=law, vector=vector) -> list[int]:
            # Like the assistant: rank everything, then drop the other law.
            _, order = index.faiss.search(vector[None].astype("float32"), len(index.passages))
            return [int(i) for i in order[0] if not law or index.passages[i].article.law == law][:K]

        def with_qdrant(exact: bool, question=question, vector=vector, flt=flt) -> list[int]:
            result = client.query_points(
                names[question["lang"]],
                query=vector.tolist(),
                query_filter=flt,
                limit=K,
                search_params=models.SearchParams(exact=exact),
            )
            return [int(p.id) for p in result.points]

        calls = {
            "faiss_exact": with_faiss,
            "qdrant_exact": lambda call=with_qdrant: call(True),
            "qdrant_hnsw": lambda call=with_qdrant: call(False),
        }
        for engine, call in calls.items():
            found[engine].append(call())
            for _ in range(REPEATS):
                start = time.perf_counter()
                call()
                times[engine].append(1000 * (time.perf_counter() - start))

    answerable = [n for n, q in enumerate(questions) if q["gold"]]
    summary: dict = {
        "passages": {lang: len(i.passages) for lang, i in retriever.indexes.items()},
        "questions": len(questions),
        "indexed_vectors": {lang: client.get_collection(n).indexed_vectors_count for lang, n in names.items()},
        "qdrant_version": client.info().version,
        "engines": {},
    }
    for engine in engines:
        overlap = [len(set(a) & set(b)) / len(a) for a, b in zip(found[engine], found["faiss_exact"], strict=True)]
        ranked = {
            n: articles_of(retriever.indexes[questions[n]["lang"]], found[engine][n]) for n in range(len(questions))
        }
        summary["engines"][engine] = {
            "overlap_at_10_with_exact": interval(overlap),
            "same_order": sum(a == b for a, b in zip(found[engine], found["faiss_exact"], strict=True)),
            "article_recall_at_4": interval([bool(set(ranked[n][:4]) & set(questions[n]["gold"])) for n in answerable]),
            "mrr_at_10_passages": interval([reciprocal_rank(ranked[n], questions[n]["gold"]) for n in answerable]),
            "latency_ms_p50": round(float(np.percentile(times[engine], 50)), 2),
            "latency_ms_p95": round(float(np.percentile(times[engine], 95)), 2),
        }
        print(engine, summary["engines"][engine])
    (RESULTS / "vectors.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
