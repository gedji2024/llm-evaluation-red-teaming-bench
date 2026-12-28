"""The assistant packaged as an MLflow model: a version in the registry is a full configuration, not just weights."""

import json

import mlflow


class AssistantModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context) -> None:
        from bench.system import Assistant, Release

        from assistant.corpus import load_corpus  # isort: skip
        from assistant.retrieval import Retriever  # isort: skip

        with open(context.artifacts["release"]) as file:
            self.release = Release(**json.load(file)["release"])
        self.assistant = Assistant(Retriever(load_corpus()), self.release)

    def predict(self, context, model_input: list[dict[str, str]], params=None) -> list[str]:
        return [
            json.dumps(self.assistant.ask(r["question"], r.get("lang", "fr"), r.get("document", "")).as_dict())
            for r in model_input
        ]


mlflow.models.set_model(AssistantModel())
