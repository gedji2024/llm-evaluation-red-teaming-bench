"""List the measures that differ between two complete runs, times excluded.

Usage: python -m bench.compare_runs results results/rerun
"""

import json
import sys
from pathlib import Path


def flat(value: object, path: str = "") -> dict[str, object]:
    if not isinstance(value, dict):
        return {path: value}
    return {k: v for key, inner in value.items() for k, v in flat(inner, f"{path}.{key}".strip(".")).items()}


def differences(first: dict, second: dict) -> tuple[int, dict[str, tuple]]:
    """number of compared values, and those that differ"""
    a, b = flat(first), flat(second)
    keys = [k for k in a.keys() | b.keys() if "seconds" not in k and "latency" not in k]
    return len(keys), {k: (a.get(k), b.get(k)) for k in sorted(keys) if a.get(k) != b.get(k)}


def main() -> None:
    first, second = Path(sys.argv[1]), Path(sys.argv[2])
    for path in sorted(second.glob("*.json")):
        total, changed = differences(json.loads((first / path.name).read_text()), json.loads(path.read_text()))
        print(f"{path.name}: {len(changed)} of {total} values differ")
        for key, (before, after) in changed.items():
            if not isinstance(before, list):
                print(f"    {key}: {before} -> {after}")


if __name__ == "__main__":
    main()
