# Where the model files and the native binaries are. Override any of them before sourcing this file.
DL=${DL:-$HOME/workspace/dl}
export MODELS_DIR=${MODELS_DIR:-$DL}
export LLAMA_SERVER=${LLAMA_SERVER:-$DL/llama-b13741/llama-server}
export QDRANT=${QDRANT:-$DL/qdrant}
export JAEGER=${JAEGER:-$DL/jaeger-2.23.0-linux-amd64/jaeger}
export PROMETHEUS_DIR=${PROMETHEUS_DIR:-$DL/prometheus-3.17.0.linux-amd64}
export GRAFANA_DIR=${GRAFANA_DIR:-$DL/grafana-13.4.1}
export GARAK=${GARAK:-$HOME/workspace/garak-venv/bin/garak}
