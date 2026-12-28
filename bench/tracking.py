"""MLflow: one run per evaluation, one registered version per release, and an alias moved only by the quality gate.

Usage: python -m bench.tracking log       log every result file and register both releases
       python -m bench.tracking promote   run the gate on the newest version of each release; move `champion` if it passes
       python -m bench.tracking show
"""

import hashlib
import json
import logging
import sys
from dataclasses import asdict

import mlflow
from mlflow import MlflowClient

from bench.config import JUDGES, RESULTS, ROOT, RUN, SEED
from bench.defense import DURATION, FACTS_PROMPT, FACTS_SCHEMA, LEAK_WORDS
from bench.gate import evaluate, flat_metrics
from bench.system import RELEASES

MODEL = "privacy-assistant"


def connect() -> MlflowClient:
    RUN.mkdir(exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{RUN}/mlflow.db")
    if mlflow.get_experiment_by_name("rag-assurance") is None:
        mlflow.create_experiment("rag-assurance", artifact_location=(RUN / "mlartifacts").as_uri())
    mlflow.set_experiment("rag-assurance")
    logging.getLogger("mlflow").setLevel(logging.ERROR)
    return MlflowClient()


def digest(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:12]


def log() -> None:
    client = connect()
    judge = json.loads((RESULTS / "judge_summary.json").read_text())
    for name, scores in judge["pointwise"].items():
        with mlflow.start_run(run_name=f"judge {name}"):
            mlflow.set_tag("kind", "judge")
            mlflow.log_params(
                {"judge": name, "prompt": scores["prompt"], "threshold": scores["threshold"], "seed": SEED}
                | {"file": JUDGES.get(name, "no language model"), "test_sha": digest_file("data/judge/test.jsonl")}
            )
            mlflow.log_metrics({k: v["mean"] for k, v in scores.items() if isinstance(v, dict) and "mean" in v})
            mlflow.log_artifact(str(RESULTS / "judge_summary.json"))
    for release in RELEASES.values():
        with mlflow.start_run(run_name=f"release {release.name}") as run:
            mlflow.set_tag("kind", "release")
            controls = digest(FACTS_PROMPT, FACTS_SCHEMA, DURATION.pattern, LEAK_WORDS)
            mlflow.log_params(asdict(release) | {"controls_sha": controls if release.quarantine else "none"})
            mlflow.log_metrics(flat_metrics(release.name))
            card = RUN / "release.json"
            card.write_text(json.dumps({"release": asdict(release), "controls_sha": controls}, indent=2))
            info = mlflow.pyfunc.log_model(
                name="assistant",
                python_model=str(ROOT / "bench" / "release_model.py"),
                artifacts={"release": str(card)},
                pip_requirements=[],  # the environment is pinned by requirements.lock at the root of the repository
                registered_model_name=MODEL,
            )
            version = info.registered_model_version
            client.set_model_version_tag(MODEL, version, "release", release.name)
            client.set_registered_model_alias(MODEL, release.name, version)
            print(f"{MODEL} version {version} = {release.name}, run {run.info.run_id}")


def digest_file(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()[:12]


def promote() -> None:
    """The alias `champion` is what the service loads. A version that fails the gate is refused, with the reason."""
    client = connect()
    for release in RELEASES:
        version = client.get_model_version_by_alias(MODEL, release)
        checks = evaluate(release)
        failed = [c["id"] for c in checks if not c["passed"]]
        client.set_model_version_tag(
            MODEL, version.version, "gate", "failed: " + ", ".join(failed) if failed else "passed"
        )
        if not failed:
            client.set_registered_model_alias(MODEL, "champion", version.version)
        print(f"version {version.version} ({release}):", f"refused, {failed}" if failed else "promoted to champion")


def show() -> None:
    client = connect()
    for v in sorted(client.search_model_versions(f"name='{MODEL}'"), key=lambda v: int(v.version)):
        print(v.version, v.aliases, v.tags)


if __name__ == "__main__":
    {"log": log, "promote": promote, "show": show}[sys.argv[1]]()
