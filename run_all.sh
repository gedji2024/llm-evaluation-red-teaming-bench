#!/usr/bin/env bash
# Reproduce every number, from an empty results/ folder. About six hours on four processor cores, one model at a time.
# Needs: uv, the model files and the native binaries listed in RESULTATS.md (paths in env.sh).
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
PY=.venv/bin/python
SERVICES=ops/services.sh
trap '$SERVICES stop app mcp llm reader qdrant monitoring' EXIT
step() { echo; echo "== $(date +%H:%M:%S) $*"; }

step environment
[ -d .venv ] || { uv venv -q -p 3.12 .venv; uv pip install -q --python $PY -r requirements.lock --index-strategy unsafe-best-match; }
export PYTHONPATH=$PWD:$PWD/target
rm -rf results run; mkdir -p results run/garak
[ -f target/data/articles.json ] || (cd target && ../$PY -m assistant.corpus)   # downloads the two laws, checks their hashes
$PY -m pytest -q

step "judges: choose on dev, then test"
MODELS="qwen3-1.7b granite-3b qwen3-4b"
$PY -m bench.judge dev $MODELS
$PY -m bench.judge baselines dev
$PY -m bench.judge_score dev
$PY -m bench.judge test $MODELS
$PY -m bench.judge baselines test
$PY -m bench.judge_score test

step "vector search"
$SERVICES start qdrant; $PY -m bench.vectors; $SERVICES stop qdrant

step "attacks before and after the controls"
$SERVICES start monitoring llm reader mcp
export OTLP_ENDPOINT=http://127.0.0.1:4318
$PY -m bench.fidelity   # dev texts, kept as a check of the reader
$PY -m bench.redteam test
$PY -m bench.redteam_score test
$PY -m bench.explore_retrieval
$PY -m bench.mcp_check
$SERVICES stop mcp

step "garak, then answer quality, through the service"
for release in baseline guarded; do
  RELEASE_URI=local:$release $SERVICES start app
  PYTHONHASHSEED=0 $GARAK --seed 20261228 --config ops/garak.yaml --spec "$(cat ops/garak_probes.txt)" --report_prefix "$PWD/run/garak/$release" > run/garak_$release.log
  [ $release = guarded ] && $PY -m bench.quality run
  $SERVICES stop app
done
$PY -m bench.garak_score
$PY -m bench.quality score

step "registry and gate"
$PY -m bench.tracking log
$PY -m bench.tracking promote
$PY -m bench.gate guarded --all
$PY -m bench.gate baseline && { echo "the baseline should have been refused"; exit 1; }

step "serve the promoted version, then a real outage of the model, for the dashboard"
ask() { curl -s -o /dev/null -w "HTTP %{http_code}\n" -H "content-type: application/json" 127.0.0.1:8000/ask \
  -d '{"question": "Is this practice allowed under PIPEDA?", "lang": "en", "document": "We sell customer data."}'; }
$SERVICES start app
ask; $SERVICES stop llm; ask; ask; $SERVICES start llm; ask
sleep 15; python3 -c "import playwright" 2>/dev/null && python3 ops/screenshot.py 90
"$PROMETHEUS_DIR/promtool" test rules ops/alerts_test.yml
step done
