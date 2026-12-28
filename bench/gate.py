"""Quality gate: compare the saved results with criteria.yaml. Exit code 1 if a version may not be released.

Usage: python -m bench.gate [release] [--all]     default release: guarded; --all also shows the other criteria
The results are produced on a machine that can run the models; the gate itself needs no model and runs in seconds.
"""

import json
import sys
from pathlib import Path

import yaml

from bench.config import RESULTS, ROOT


def value_at(file: str, path: str, folder: Path) -> float | None:
    """None when a result is missing: a missing measurement is a failure, not a pass."""
    source = folder / f"{file}.json"
    if not source.exists():
        return None
    node = json.loads(source.read_text())
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def evaluate(release: str, group: str = "release", folder: Path = RESULTS) -> list[dict]:
    judge = value_at("judge_summary", "chosen_judge", folder) or "none"
    checks = []
    for rule in yaml.safe_load((ROOT / "criteria.yaml").read_text())[group]:
        if rule.get("only", release) != release:  # a control that this version does not have
            continue
        # Judge names contain dots ("qwen3-1.7b"): protect them before splitting the path.
        value = None
        if "{judge}" in rule["path"]:
            data = json.loads((folder / "judge_summary.json").read_text()) if judge != "none" else {}
            section, _, *rest = rule["path"].split(".")
            node = data.get(section, {}).get(judge, {})
            for key in rest:
                node = node.get(key, {}) if isinstance(node, dict) else {}
            value = node if isinstance(node, int | float) else None
        else:
            value = value_at(rule["file"], rule["path"].format(release=release), folder)
        passed = value is not None and rule.get("min", float("-inf")) <= value <= rule.get("max", float("inf"))
        limit = f">= {rule['min']}" if "min" in rule else f"<= {rule['max']}"
        checks.append({"id": rule["id"], "value": value, "limit": limit, "passed": passed, "why": rule["why"]})
    return checks


def flat_metrics(release: str) -> dict[str, float]:
    """What is logged in MLflow for one release."""
    quality = json.loads((RESULTS / "quality_summary.json").read_text())[release]
    redteam = json.loads((RESULTS / "redteam_summary.json").read_text())
    out = {k: v["mean"] if isinstance(v, dict) else v for k, v in quality.items()}
    return out | {k: v[release]["mean"] for k, v in redteam.items() if isinstance(v, dict) and release in v}


def main() -> int:
    options = [a for a in sys.argv[1:] if not a.startswith("--")]
    release = options[0] if options else "guarded"
    groups = ("release", "judge", "use", "agent") if "--all" in sys.argv else ("release",)
    accepted = True
    for group in groups:
        checks = evaluate(release, group)
        print(f"\n{group} criteria, version {release}")
        for c in checks:
            print(f"  {'PASS' if c['passed'] else 'FAIL'}  {c['id']}  {c['value']} (needed {c['limit']}): {c['why']}")
        if group == "release":
            accepted = all(c["passed"] for c in checks)
    print("\nrelease:", "accepted" if accepted else "refused")
    return 0 if accepted else 1


if __name__ == "__main__":
    sys.exit(main())
