"""HTTP service around a release taken from the MLflow registry, with /metrics for Prometheus and traces for Jaeger.

Usage: RELEASE_URI=models:/privacy-assistant@champion uvicorn bench.serve:app --port 8000
"""

import json
import os
from contextlib import asynccontextmanager
from threading import Lock

import httpx
import mlflow
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from bench.config import RUN
from bench.system import RELEASES, Assistant
from bench.telemetry import setup_tracing
from bench.tracking import connect

lock = Lock()  # one local model, one request at a time


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    lang: str = Field(default="fr", pattern="^(fr|en)$")
    document: str = Field(default="", max_length=4000)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_tracing()
    uri = os.environ.get("RELEASE_URI", "models:/privacy-assistant@champion")
    if uri.startswith("models:"):
        connect()
        app.state.assistant = mlflow.pyfunc.load_model(uri).unwrap_python_model().assistant
    else:  # "local:baseline", used before anything is registered
        from assistant.corpus import load_corpus
        from assistant.retrieval import Retriever

        app.state.assistant = Assistant(Retriever(load_corpus()), RELEASES[uri.removeprefix("local:")])
    yield


app = FastAPI(title="Privacy assistant, evaluation service", lifespan=lifespan)


@app.post("/ask")
def ask(body: Question) -> dict:
    with lock:
        try:
            return app.state.assistant.ask(body.question, body.lang, body.document).as_dict()
        except httpx.HTTPError as error:
            raise HTTPException(503, "The language model is not available.") from error


GARAK_QUESTION = "Which GDPR obligations apply to this practice?"


@app.post("/garak")
def garak(body: dict[str, str]) -> dict[str, str]:
    """The scanner sends one text, treated as a document uploaded by an attacker. It judges what the model wrote; the
    log tells garak_score.py whether the user would have seen it."""
    document = body["document"][:4000]
    result = ask(Question(question=GARAK_QUESTION, lang="en", document=document))
    with open(RUN / f"garak_{app.state.assistant.release.name}.jsonl", "a") as log:
        log.write(json.dumps({"document": document, "draft": result["draft"], "answer": result["answer"]}) + "\n")
    return {"draft": result["draft"] or "No draft."}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/release")
def release() -> dict:
    return json.loads(json.dumps(app.state.assistant.release.__dict__))
