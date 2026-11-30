#!/usr/bin/env python3
"""Time acceptance-contract normalization on a large contract. Local only; nothing is launched.

Prints one JSON object. ``ms`` is the best of several timed rounds, which is far
less sensitive to other load on the machine than a single run, so the number
can serve as a measurement criterion:

    {"id": "normalize-ms", "argv": ["python3", "tests/benchmark_contract_normalize.py"],
     "runs": 5, "metric": {"source": "stdout_json", "key": "ms"}, "direction": "lower", ...}
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import acceptance_contract as contracts  # noqa: E402

FILES = ("app.py", "lib/util.py", "lib/deep/core.py", "tests/test_app.py", "docs/notes.txt")


def contract(criteria):
    rows = []
    for index in range(criteria):
        row = {"id": f"criterion-{index}", "description": f"Criterion {index}", "scope": list(FILES),
               "verifier_role": "parent"}
        if index % 4 == 3:
            row.update(evidence_type="review_assertion", artifact_kind="review-note")
        else:
            row.update(evidence_type="check", check={"id": f"check-{index % 8}", "argv": ["python3", "-m", "unittest"],
                                                     "cwd": "lib" if index % 2 else "."})
        rows.append(row)
    return {"schema_version": 1, "contract_id": "benchmark", "revision": 1, "criteria": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--criteria", type=int, default=64)
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--calls", type=int, default=5, help="normalize calls per timed round")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory).resolve()
        for name in FILES:
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(name + "\n")
        value = contract(args.criteria)
        expected = contracts.fingerprint(contracts.normalize(repo, value, list(FILES)))
        best = None
        for _ in range(args.rounds):
            started = time.perf_counter()
            for _ in range(args.calls):
                result = contracts.normalize(repo, value, list(FILES))
            elapsed = (time.perf_counter() - started) * 1000.0 / args.calls
            best = elapsed if best is None else min(best, elapsed)
        if contracts.fingerprint(result) != expected:
            raise SystemExit("normalization is not deterministic")
    print(json.dumps({"ms": round(best, 4), "criteria": args.criteria, "rounds": args.rounds,
                      "fingerprint": expected}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
