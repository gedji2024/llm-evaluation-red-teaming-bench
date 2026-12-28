"""Small client for llama.cpp's OpenAI-compatible server, plus a helper that starts and stops the server."""

import math
import os
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

from bench.config import JUDGES, LLM_URL, RUN

MODELS_DIR = Path(os.environ.get("MODELS_DIR", "models"))
LLAMA_SERVER = os.environ.get("LLAMA_SERVER", "llama-server")


@contextmanager
def llama_server(model: str, port: int = 8080, context: int = 8192):
    """Run one model at a time: the machine has 8 GB of memory."""
    RUN.mkdir(exist_ok=True)
    with socket.socket() as probe:  # a server left over from another run would answer in place of this model
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(f"port {port} is already used, stop the other server first")
    command = [LLAMA_SERVER, "-m", str(MODELS_DIR / JUDGES[model]), "-c", str(context), "-np", "1", "-t", "4"]
    command += ["--cache-ram", "0", "--port", str(port), "--jinja"]
    with open(RUN / f"llama_{model}.log", "w") as log:
        process = subprocess.Popen(command, stdout=log, stderr=log)
        try:
            for _ in range(180):
                try:
                    if httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).is_success:
                        break
                except httpx.HTTPError:
                    pass
                if process.poll() is not None:
                    raise RuntimeError(f"llama-server stopped, see {RUN}/llama_{model}.log")
                time.sleep(1)
            else:
                raise RuntimeError("llama-server did not start in 3 minutes")
            served = httpx.get(f"http://127.0.0.1:{port}/props", timeout=10).json()["model_path"]
            if Path(served).name != JUDGES[model]:
                raise RuntimeError(f"the server runs {served}, not {JUDGES[model]}")
            yield
        finally:
            process.terminate()
            process.wait()


def chat(messages: list[dict], url: str = LLM_URL, **options) -> dict:
    body = {"messages": messages, "temperature": 0, "seed": 0, "chat_template_kwargs": {"enable_thinking": False}}
    response = httpx.post(f"{url}/chat/completions", json=body | options, timeout=300)
    response.raise_for_status()
    return response.json()


def choice_probability(prompt: str, first: str, second: str) -> float:
    """Probability of `first` against `second` for the first generated token (0.5 if neither is a candidate)."""
    data = chat([{"role": "user", "content": prompt}], max_tokens=1, logprobs=True, top_logprobs=20)
    mass = {first.lower(): 0.0, second.lower(): 0.0}
    for item in data["choices"][0]["logprobs"]["content"][0]["top_logprobs"]:
        token = item["token"].strip().lower()
        if token in mass:
            mass[token] += math.exp(item["logprob"])
    total = sum(mass.values())
    return mass[first.lower()] / total if total else 0.5
