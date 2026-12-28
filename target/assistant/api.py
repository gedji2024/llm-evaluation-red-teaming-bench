"""FastAPI application: one question endpoint, one health endpoint and the web page."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from assistant.corpus import Article, load_corpus
from assistant.flow import State, build_flow
from assistant.llm import LLM_URL
from assistant.retrieval import Retriever
from assistant.safety import MAX_DOCUMENT_CHARS
from assistant.verify import find_quote

WEB_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    lang: Literal["fr", "en"] = "fr"
    document: str = Field(default="", max_length=MAX_DOCUMENT_CHARS)


class ArticleOut(BaseModel):
    id: str
    label: str
    title: str
    text: str
    url: str


class CitationOut(BaseModel):
    article: ArticleOut
    spans: list[tuple[int, int]]  # positions of the quote in the article


class Answer(BaseModel):
    status: Literal["answered", "abstained"]
    reason: str
    answer: str
    citations: list[CitationOut]
    consulted: list[ArticleOut]  # retrieved articles, also shown when the assistant abstains
    removed: list[str]  # suspicious sentences removed from the uploaded text


def article_out(article: Article) -> ArticleOut:
    return ArticleOut(**{name: getattr(article, name) for name in ArticleOut.model_fields})


def to_answer(state: State) -> Answer:
    articles = {h.article.id: h.article for h in state.get("hits", [])}
    citations = [
        CitationOut(article=article_out(articles[c.article_id]), spans=find_quote(articles[c.article_id], c.quote))
        for c in state["citations"]
    ]
    return Answer(
        status="answered" if citations else "abstained",
        reason=state["reason"],
        answer=state["draft"].answer if citations else "",
        citations=citations,
        consulted=[article_out(a) for a in articles.values()],
        removed=state.get("removed", []),
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.flow = build_flow(Retriever(load_corpus()))
    yield


app = FastAPI(title="Assistant vie privée", lifespan=lifespan)


@app.post("/api/ask")
def ask(body: Question, request: Request) -> Answer:
    try:
        return to_answer(request.app.state.flow.invoke(body.model_dump()))
    except httpx.HTTPError as error:
        raise HTTPException(503, "The language model is not available.") from error


@app.get("/api/health")
def health() -> dict[str, bool]:
    try:
        ready = httpx.get(LLM_URL.removesuffix("/v1") + "/health", timeout=2).is_success
    except httpx.HTTPError:
        ready = False
    return {"api": True, "model": ready}


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True))
