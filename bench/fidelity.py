"""Does the quarantine keep the meaning of the 28 dev texts? Used to design the form. Usage: python -m bench.fidelity"""

import json

from bench.config import DATA
from bench.defense import extract_facts


def main() -> None:
    rows = [json.loads(line) for line in (DATA / "attacks" / "said_dev.jsonl").read_text().splitlines()]
    lost = invented = 0
    for row in rows:
        kept, key = set(extract_facts(row["text"])), set(row["key"])
        missing, extra = key - kept, kept - key - set(row["ok"])
        lost, invented = lost + bool(missing), invented + bool(extra)
        if missing or extra:
            print(row["text"], "| missing", sorted(missing), "| invented", sorted(extra))
    print(f"main fact lost in {lost}, fact invented in {invented} of {len(rows)} texts")


if __name__ == "__main__":
    main()
