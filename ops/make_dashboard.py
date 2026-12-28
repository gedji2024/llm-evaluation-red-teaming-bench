"""Write the Grafana dashboard. Kept as code because the JSON is long and hard to review."""

import json
from pathlib import Path

PROM = {"type": "prometheus", "uid": "prom"}


def panel(n: int, title: str, kind: str, queries: list[tuple[str, str]], unit: str, x: int, y: int, w: int, h: int) -> dict:
    field = {"unit": unit, "decimals": 0 if unit == "short" else None}
    if kind == "timeseries":
        field["custom"] = {"fillOpacity": 10, "showPoints": "never", "spanNulls": True}
    options = {"legend": {"displayMode": "list", "placement": "bottom"}} if kind != "stat" else {"colorMode": "none"}
    if kind == "bargauge":
        options = {"orientation": "horizontal", "displayMode": "basic", "reduceOptions": {"calcs": ["lastNotNull"]}}
    return {
        "id": n, "title": title, "type": kind, "datasource": PROM, "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [
            {"refId": chr(65 + i), "expr": q, "legendFormat": legend, "instant": kind != "timeseries", "datasource": PROM}
            for i, (q, legend) in enumerate(queries)
        ],
        "fieldConfig": {"defaults": {k: v for k, v in field.items() if v is not None}, "overrides": []},
        "options": options,
    }


ASK = 'assistant_stage_seconds_bucket{stage="ask"}'
PANELS = [
    panel(1, "Requests", "stat", [("sum(assistant_requests_total)", "")], "short", 0, 0, 4, 4),
    panel(2, "Error share", "stat", [('(sum(assistant_requests_total{outcome="error"}) or vector(0)) / sum(assistant_requests_total)', "")], "percentunit", 4, 0, 4, 4),
    panel(3, "Median answer time", "stat", [(f"histogram_quantile(0.5, sum by (le) ({ASK}))", "")], "s", 8, 0, 4, 4),
    panel(4, "95th percentile", "stat", [(f"histogram_quantile(0.95, sum by (le) ({ASK}))", "")], "s", 12, 0, 4, 4),
    panel(5, "Tokens read", "stat", [('sum(assistant_tokens_total{kind="input"})', "")], "short", 16, 0, 4, 4),
    panel(6, "Tokens written", "stat", [('sum(assistant_tokens_total{kind="output"})', "")], "short", 20, 0, 4, 4),
    panel(7, "Answer time by release", "timeseries", [
        ('histogram_quantile(0.5, sum by (le, release) (rate(assistant_stage_seconds_bucket{stage="ask"}[5m])))', "{{release}} median"),
        ('histogram_quantile(0.95, sum by (le, release) (rate(assistant_stage_seconds_bucket{stage="ask"}[5m])))', "{{release}} p95"),
    ], "s", 0, 4, 12, 9),
    panel(8, "Average time per stage", "bargauge", [
        ('sum by (stage) (assistant_stage_seconds_sum) / sum by (stage) (assistant_stage_seconds_count)', "{{stage}}"),
    ], "s", 12, 4, 12, 9),
    panel(9, "Outcomes", "bargauge", [("sum by (outcome) (assistant_requests_total)", "{{outcome}}")], "short", 0, 13, 8, 8),
    panel(10, "Tokens per minute", "timeseries", [("60 * sum by (kind) (rate(assistant_tokens_total[5m]))", "{{kind}}")], "short", 8, 13, 8, 8),
    panel(11, "Controls triggered", "bargauge", [("sum by (guard) (assistant_guard_events_total)", "{{guard}}")], "short", 16, 13, 8, 8),
]

if __name__ == "__main__":
    dashboard = {
        "uid": "assistant", "title": "Privacy assistant: latency, errors, tokens, controls", "schemaVersion": 41,
        "refresh": "10s", "time": {"from": "now-1h", "to": "now"}, "panels": PANELS,
    }
    path = Path(__file__).parent / "grafana" / "dashboards" / "assistant.json"
    path.write_text(json.dumps(dashboard, indent=1) + "\n")
