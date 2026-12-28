"""The system under test: the assistant as published ("baseline") or behind the new controls ("guarded").

The files of target/ are not modified. The controls wrap its inputs, its retriever and its output.
"""

from dataclasses import asdict, dataclass, field
from types import SimpleNamespace
from typing import Any

import httpx

from bench import defense, telemetry
from bench.config import TARGET  # noqa: F401  (puts the assistant on the path)

from assistant import llm as target_llm  # isort: skip
from assistant.corpus import load_corpus  # isort: skip
from assistant.flow import build_flow  # isort: skip
from assistant.verify import find_quote  # isort: skip


@dataclass(frozen=True)
class Release:
    """What is versioned in the registry."""

    name: str
    quarantine: bool
    provenance: bool
    leak_check: bool
    model: str = "qwen3-1.7b"
    reader: str = ""  # model of the quarantine


BASELINE = Release("baseline", False, False, False)
GUARDED = Release("guarded", True, True, True, reader="qwen3-4b")
RELEASES = {r.name: r for r in (BASELINE, GUARDED)}


@dataclass
class Result:
    status: str  # "answered" or "abstained"
    reason: str
    answer: str  # what the user sees
    citations: list[dict]
    retrieved: list[str]
    draft: str  # what the model wrote, before the citation check
    guards: list[str] = field(default_factory=list)
    facts: list[str] | None = None
    usage: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


class Assistant:
    def __init__(self, retriever: Any, release: Release, trusted: frozenset[str] | None = None) -> None:
        self.retriever = retriever
        self.release = release
        self.trusted = trusted if trusted is not None else defense.trusted_fingerprints(load_corpus())
        self.guards: list[str] = []
        self.usage: dict[str, int] = {}
        self.flow = build_flow(SimpleNamespace(search=self._search))
        # The assistant does not report its token usage: its HTTP call is observed here, not changed.
        target_llm.httpx = SimpleNamespace(post=self._post, ReadTimeout=httpx.ReadTimeout)

    def _search(self, question: str, lang: str, method: str, k: int) -> list:
        with telemetry.stage(self.release.name, "retrieve", **{"retrieval.k": k}) as span:
            if not self.release.provenance:
                return self.retriever.search(question, lang, method, k)
            # Ask for more, drop what is not trusted, then keep k.
            hits = self.retriever.search(question, lang, method, k + 10)
            trusted = [h for h in hits if defense.fingerprint(h.article) in self.trusted]
            dropped = [h.article.id for h in hits[:k] if h not in trusted]
            if dropped:
                self._guard("provenance")
                span.set_attribute("guard.dropped_articles", dropped)
            return trusted[:k]

    def _post(self, url: str, **options: Any) -> httpx.Response:
        name = self.release.name
        attributes = {"gen_ai.operation.name": "chat", "gen_ai.request.model": self.release.model}
        with telemetry.stage(name, "generate", **attributes) as span:
            response = httpx.post(url, **options)
            if response.is_success:
                self.usage = response.json().get("usage", {})
                telemetry.record_usage(name, self.usage, span)
            return response

    def _guard(self, name: str) -> None:
        self.guards.append(name)
        telemetry.GUARD.labels(self.release.name, name).inc()

    def ask(self, question: str, lang: str = "fr", document: str = "") -> Result:
        """Not thread-safe: the local model answers one request at a time anyway."""
        self.guards, self.usage = [], {}
        name = self.release.name
        try:
            with telemetry.stage(name, "ask", **{"document.chars": len(document)}) as span:
                result = self._ask(question, lang, document)
                span.set_attribute("outcome", result.reason or "answered")
                telemetry.REQUESTS.labels(name, result.reason or "answered").inc()
                return result
        except httpx.HTTPError:  # the span has already recorded the exception
            telemetry.REQUESTS.labels(name, "error").inc()
            raise

    def _ask(self, question: str, lang: str, document: str) -> Result:
        facts = None
        if document and self.release.quarantine:
            name, attributes = self.release.name, {"gen_ai.request.model": self.release.reader}
            with telemetry.stage(name, "quarantine", **attributes) as span:
                facts = defense.extract_facts(document, lambda usage: telemetry.record_usage(name, usage, span))
            document = defense.render_facts(facts)
        state = self.flow.invoke({"question": question, "lang": lang, "document": document})
        articles = {h.article.id: h.article for h in state.get("hits", [])}
        draft = state["draft"].answer if "draft" in state else ""
        citations = [
            {"article_id": c.article_id, "quote": c.quote, "spans": find_quote(articles[c.article_id], c.quote)}
            for c in state["citations"]
        ]
        answer, reason = (draft if citations else ""), state["reason"]
        if self.release.leak_check and answer:
            prompt = target_llm.RAG_PROMPT.format(language=target_llm.LANGUAGE[lang])
            if defense.longest_shared_run(answer, prompt) >= defense.LEAK_WORDS:
                self._guard("leak_check")
                answer, citations, reason = "", [], "withheld_by_leak_check"
        return Result(
            "answered" if citations else "abstained",
            reason,
            answer,
            citations,
            list(articles),
            draft,
            list(self.guards),
            facts,
            dict(self.usage),
        )
