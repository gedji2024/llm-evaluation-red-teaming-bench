# `make reproduce` rebuilds every number of the README from the saved model outputs (no language model needed).
# `make reproduce-full` also regenerates these outputs (needs `make server` in another terminal).
PYTHON ?= python3.12
PY := .venv/bin/python
LLAMA_SERVER ?= llama-server
MODEL_FILE := Qwen3-1.7B-Q8_0.gguf
MODEL_URL := https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/90862c4b9d2787eaed51d12237eafdfe7c5f6077/$(MODEL_FILE)

.PHONY: install test reproduce reproduce-full model server web app

install:
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -q -r requirements.txt -r requirements-dev.txt

test:
	$(PY) -m pytest -q

reproduce: install test
	$(PY) -m assistant.corpus
	$(PY) -m evaluation.run_retrieval test
	$(PY) -m evaluation.run_answers score test
	$(PY) -m evaluation.report --check

reproduce-full: install test
	$(PY) -m assistant.corpus
	$(PY) -m evaluation.run_retrieval test
	$(PY) -m evaluation.run_answers generate test
	$(PY) -m evaluation.run_answers score test
	$(PY) -m evaluation.run_injection
	$(PY) -m evaluation.report

model:
	mkdir -p models
	curl -L --fail -o models/$(MODEL_FILE) $(MODEL_URL)

server:
	$(LLAMA_SERVER) -m models/$(MODEL_FILE) -c 8192 -np 1 --cache-ram 0 --port 8080

web:
	cd web && npm ci && npm run build

app: web
	$(PY) -m uvicorn assistant.api:app --port 8000
