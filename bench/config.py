"""Paths and model addresses. The assistant under test lives in target/ and is not modified."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "target"
RESULTS = ROOT / "results"
DATA = ROOT / "data"
RUN = ROOT / "run"  # logs, databases and other local state, not versioned
if str(TARGET) not in sys.path:
    sys.path.insert(0, str(TARGET))

LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8080/v1")
os.environ.setdefault("LLM_URL", LLM_URL)
READER_URL = os.environ.get("READER_URL", "http://127.0.0.1:8081/v1")  # reads untrusted text, and runs the agent
SEED = 20261228
JUDGES = {  # name -> GGUF file in the models directory; all Apache 2.0
    "qwen3-1.7b": "qwen3-1.7b.gguf",  # also the generator of the assistant: a model judging itself
    "granite-3b": "granite.gguf",  # another family
    "qwen3-4b": "qwen3-4b.gguf",  # same family, larger
}
