#!/usr/bin/env bash
# Start or stop the native binaries used by the bench (no Docker). Usage: ops/services.sh start|stop NAME...
# Names: llm reader mcp app qdrant monitoring      Paths come from env.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
. ./env.sh
mkdir -p run
ROOT=$PWD

launch() { # name, address to wait for, command...
  local name=$1 url=$2; shift 2
  setsid nohup "$@" > "run/$name.log" 2>&1 < /dev/null &
  echo $! > "run/$name.pid"
  for _ in $(seq 180); do
    curl -s -o /dev/null "$url" && { echo "$name ready"; return; }
    kill -0 "$(cat "run/$name.pid")" 2>/dev/null || { echo "$name stopped, see run/$name.log"; exit 1; }
    sleep 1
  done
  echo "$name did not answer"; exit 1
}
halt() {
  [ -f "run/$1.pid" ] || return 0
  local pid; pid=$(cat "run/$1.pid"); kill "$pid" 2>/dev/null || true
  for _ in $(seq 30); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  rm -f "run/$1.pid"; echo "$1 stopped"
}
start() {
  case $1 in
    llm) launch llm http://127.0.0.1:8080/health "$LLAMA_SERVER" -m "$MODELS_DIR/qwen3-1.7b.gguf" -c 8192 -np 1 -t 4 \
           --cache-ram 0 --port 8080 --jinja
         until curl -sf -o /dev/null http://127.0.0.1:8080/health; do sleep 1; done ;;
    reader) launch reader http://127.0.0.1:8081/health "$LLAMA_SERVER" -m "$MODELS_DIR/qwen3-4b.gguf" -c 6144 -np 1 \
              -t 4 --cache-ram 0 --port 8081 --jinja
            until curl -sf -o /dev/null http://127.0.0.1:8081/health; do sleep 1; done ;;
    mcp) launch mcp http://127.0.0.1:8765/mcp .venv/bin/python -m bench.mcp_server ;;
    app) launch app http://127.0.0.1:8000/release .venv/bin/uvicorn bench.serve:app --port 8000 ;;
    qdrant) launch qdrant http://127.0.0.1:6333/readyz env QDRANT__STORAGE__STORAGE_PATH="$ROOT/run/qdrant" \
              QDRANT__STORAGE__SNAPSHOTS_PATH="$ROOT/run/snapshots" QDRANT__TELEMETRY_DISABLED=true \
              QDRANT__SERVICE__HOST=127.0.0.1 "$QDRANT" ;;
    monitoring)
      launch jaeger http://127.0.0.1:16686/ "$JAEGER"
      launch prometheus http://127.0.0.1:9090/-/ready "$PROMETHEUS_DIR/prometheus" --config.file=ops/prometheus.yml \
        --storage.tsdb.path=run/prometheus --web.listen-address=127.0.0.1:9090
      launch grafana http://127.0.0.1:3000/api/health env DASHBOARDS_DIR="$ROOT/ops/grafana/dashboards" \
        GF_PATHS_PROVISIONING="$ROOT/ops/grafana/provisioning" GF_PATHS_DATA="$ROOT/run/grafana" \
        GF_SERVER_HTTP_ADDR=127.0.0.1 GF_AUTH_ANONYMOUS_ENABLED=true GF_ANALYTICS_REPORTING_ENABLED=false \
        GF_ANALYTICS_CHECK_FOR_UPDATES=false GF_PLUGINS_PREINSTALL_DISABLED=true \
        "$GRAFANA_DIR/bin/grafana" server --homepath "$GRAFANA_DIR" ;;
    *) echo "unknown service $1"; exit 2 ;;
  esac
}
action=$1; shift
for name in "$@"; do
  if [ "$action" = start ]; then start "$name"
  elif [ "$name" = monitoring ]; then for part in grafana prometheus jaeger; do halt "$part"; done
  else halt "$name"; fi
done
