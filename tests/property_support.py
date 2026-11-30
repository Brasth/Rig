"""Seeded input generation for property tests (standard library only).

Every case derives its own random.Random from a base seed and a case number.
Set RIG_PROPERTY_SEED to replay a failure and RIG_PROPERTY_CASES to change the
number of cases per property.
"""
from __future__ import annotations

import copy
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

SEED = int(os.environ.get("RIG_PROPERTY_SEED", "20261130"))
CASES = int(os.environ.get("RIG_PROPERTY_CASES", "200"))
FILES = ("app.py", "lib/util.py", "lib/deep/core.py", "tests/test_app.py", "notes [draft].txt")
DIRECTORIES = (".", "lib", "lib/deep", "tests")


def cases(count=None):
    """Yield (label, rng); the label names the seed and case for replay."""
    for index in range(CASES if count is None else count):
        yield f"RIG_PROPERTY_SEED={SEED} case={index}", random.Random(f"{SEED}:{index}")


def make_repo(root):
    """A small repository with scoped files, a control directory and escapes."""
    root = Path(root).resolve()
    for name in FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name + "\n")
    for control in (".git", ".rig"):
        (root / control).mkdir()
        (root / control / "config").write_text("control\n")
    return root


def _name(rng, prefix):
    return prefix + "-" + "".join(rng.choice("abcdefgh0123456789_.") for _ in range(rng.randint(1, 8)))


def _check(rng, ident):
    argv = [sys.executable, "-c", "print(%d)" % rng.randint(0, 999)]
    argv += [_name(rng, "arg") for _ in range(rng.randint(0, 3))]
    check = {"id": ident, "argv": argv, "cwd": rng.choice(DIRECTORIES)}
    if rng.random() < 0.2:
        del check["cwd"]  # optional; normalizes to "."
    return check


def measure(rng, ident):
    metric = rng.choice([{"source": "wall_time_ms"}, {"source": "stdout_json", "key": _name(rng, "key")}])
    kind = rng.choice(["ratio", "absolute"])
    value = rng.choice([rng.randint(1, 100), round(rng.uniform(0.1, 50), 3)])
    result = {"id": ident, "argv": [sys.executable, "-c", "print(%d)" % rng.randint(0, 999)],
              "cwd": rng.choice(DIRECTORIES), "runs": rng.randint(1, 30), "metric": metric,
              "direction": rng.choice(["lower", "higher"]), "threshold": {"kind": kind, "value": value}}
    if rng.random() < 0.4:
        easier_is_larger = kind == "absolute" and result["direction"] == "lower"
        result["stretch"] = {"kind": kind, "value": value / 2 if easier_is_larger else value * 2}
    return result


def contract(rng, files=FILES):
    """A valid schema-1 contract over ``files`` with both evidence types."""
    criteria, shared = [], []
    for index in range(rng.randint(1, 8)):
        row = {"id": f"c{index}-" + _name(rng, "crit"),
               "description": "Criterion %d %s" % (index, _name(rng, "text")),
               "scope": rng.sample(list(files), rng.randint(1, len(files))),
               "verifier_role": "parent"}
        kind = rng.random()
        if kind < 0.15:
            row["evidence_type"] = "measurement"
            row["measure"] = measure(rng, f"m{index}-" + _name(rng, "measure"))
        elif kind < 0.7:
            row["evidence_type"] = "check"
            if shared and rng.random() < 0.3:
                row["check"] = copy.deepcopy(rng.choice(shared))
            else:
                row["check"] = _check(rng, f"k{index}-" + _name(rng, "check"))
                shared.append(row["check"])
            if rng.random() < 0.3:
                row["expect_fail_before"] = True
        else:
            row["evidence_type"] = "review_assertion"
            row["artifact_kind"] = _name(rng, "kind")
        criteria.append(row)
    return {"schema_version": 1, "contract_id": _name(rng, "contract"),
            "revision": rng.randint(1, 1000000), "criteria": criteria}


def shuffled(rng, value):
    """The same contract with key order, criteria order and scope order changed."""
    def keys(mapping):
        names = list(mapping)
        rng.shuffle(names)
        return {name: mapping[name] for name in names}
    rows = []
    for row in value["criteria"]:
        row = keys(copy.deepcopy(row))
        rng.shuffle(row["scope"])
        if "check" in row:
            row["check"] = keys(row["check"])
        rows.append(row)
    rng.shuffle(rows)
    return keys({**value, "criteria": rows})


def _with_check(value):
    return [row for row in value["criteria"] if row["evidence_type"] == "check"]


def semantic_mutation(rng, value):
    """Return (name, contract) changed in one meaningful, still-valid way."""
    value = copy.deepcopy(value)
    row = rng.choice(value["criteria"])
    options = ["description", "revision", "contract_id", "criterion_id", "scope", "evidence_type"]
    if _with_check(value):
        options += ["argv", "cwd", "check_id", "expect_fail_before"]
    measured = [item for item in value["criteria"] if item["evidence_type"] == "measurement"]
    if measured:
        options += ["measure_runs", "measure_threshold", "measure_direction"]
    choice = rng.choice(options)
    if choice == "description":
        row["description"] += " changed"
    elif choice == "revision":
        value["revision"] = value["revision"] % 1000000 + 1
    elif choice == "contract_id":
        value["contract_id"] += "x"
    elif choice == "criterion_id":
        row["id"] += "x"
    elif choice == "scope":
        current = set(row["scope"])
        spare = [name for name in FILES if name not in current]
        if spare:
            row["scope"] = sorted(current | {rng.choice(spare)})
        else:
            row["scope"] = sorted(current)[1:]
    elif choice.startswith("measure_"):
        target = rng.choice(measured)["measure"]
        if choice == "measure_runs":
            target["runs"] = target["runs"] % 30 + 1
        elif choice == "measure_threshold":
            target.pop("stretch", None)
            target["threshold"]["value"] += 1
        else:
            target.pop("stretch", None)  # an absolute stretch is only valid for one direction
            target["direction"] = "higher" if target["direction"] == "lower" else "lower"
    elif choice == "expect_fail_before":
        row = rng.choice(_with_check(value))
        if row.pop("expect_fail_before", None) is None:
            row["expect_fail_before"] = True
    elif choice == "evidence_type":
        if row["evidence_type"] == "review_assertion":
            del row["artifact_kind"]
            row.update(evidence_type="check", check=_check(rng, "fresh-check-id"))
        else:
            for key in ("check", "expect_fail_before", "measure"):
                row.pop(key, None)
            row.update(evidence_type="review_assertion", artifact_kind="review-note")
    else:
        target = rng.choice(_with_check(value))["check"]["id"]
        for other in _with_check(value):  # shared IDs must stay identical
            check = other["check"]
            if check["id"] != target:
                continue
            if choice == "argv":
                check["argv"] = check["argv"] + ["--changed"]
            elif choice == "cwd":
                check["cwd"] = "tests" if check.get("cwd", ".") != "tests" else "lib"
            else:
                check["id"] = target + "x"
    return choice, value


def _row(rng, value):
    return rng.choice(value["criteria"])


def _set(key, bad):
    def apply(rng, value):
        _row(rng, value)[key] = bad
    return apply


def _top(key, bad):
    def apply(rng, value):
        value[key] = bad
    return apply


def _check_field(key, bad):
    def apply(rng, value):
        row = _row(rng, value)
        row.pop("artifact_kind", None)
        row.pop("measure", None)
        row["evidence_type"] = "check"
        row["check"] = {"id": "bad-check", "argv": [sys.executable], "cwd": ".", key: bad}
    return apply


def _measure_field(key, bad):
    def apply(rng, value):
        value["criteria"].append({"id": "bad-measure", "description": "measured", "scope": [FILES[0]],
                                  "evidence_type": "measurement", "verifier_role": "parent",
                                  "measure": {**measure(rng, "bad-measure"), key: bad}})
    return apply


def _measure_with_red_flag(rng, value):
    _measure_field("runs", 3)(rng, value)
    value["criteria"][-1]["expect_fail_before"] = True


def _expect_fail(bad):
    def apply(rng, value):
        _check_field("cwd", ".")(rng, value)
        for row in value["criteria"]:
            if row.get("check", {}).get("id") == "bad-check":
                row["expect_fail_before"] = bad
    return apply


def _expect_fail_on_review(rng, value):
    row = _row(rng, value)
    row.pop("check", None)
    row.update(evidence_type="review_assertion", artifact_kind="review-note", expect_fail_before=True)


def _duplicate(rng, value):
    value["criteria"].append(copy.deepcopy(_row(rng, value)))


def _conflicting_shared_check(rng, value):
    for ident in ("dup-a", "dup-b"):
        value["criteria"].append({
            "id": ident, "description": "shared", "scope": [FILES[0]], "evidence_type": "check",
            "verifier_role": "parent", "check": {"id": "shared", "argv": [sys.executable, ident]}})


def _both_kinds(rng, value):
    row = _row(rng, value)
    row["check"] = {"id": "both", "argv": [sys.executable]}
    row["artifact_kind"] = "review-note"


INVALID = [
    ("unknown-top-key", _top("extra", 1)),
    ("unknown-criterion-key", _set("expect_magic", True)),
    ("unknown-check-key", _check_field("shell", True)),
    ("schema-version-2", _top("schema_version", 2)),
    ("schema-version-bool", _top("schema_version", True)),
    ("schema-version-text", _top("schema_version", "1")),
    ("revision-zero", _top("revision", 0)),
    ("revision-bool", _top("revision", True)),
    ("revision-float", _top("revision", 1.5)),
    ("contract-id-space", _top("contract_id", "bad id")),
    ("contract-id-list", _top("contract_id", ["x"])),
    ("criteria-empty", _top("criteria", [])),
    ("criteria-mapping", _top("criteria", {"id": "x"})),
    ("criteria-too-many", lambda rng, value: value["criteria"].extend(
        {**copy.deepcopy(value["criteria"][0]), "id": f"extra{i}"} for i in range(64))),
    ("criterion-not-mapping", lambda rng, value: value["criteria"].append("criterion")),
    ("criterion-null", lambda rng, value: value["criteria"].append(None)),
    ("duplicate-criterion-id", _duplicate),
    ("criterion-id-slash", _set("id", "a/b")),
    ("criterion-id-empty", _set("id", "")),
    ("criterion-id-number", _set("id", 7)),
    ("description-empty", _set("description", "   ")),
    ("description-long", _set("description", "x" * 2049)),
    ("description-nul", _set("description", "a\0b")),
    ("description-number", _set("description", 3)),
    ("scope-empty", _set("scope", [])),
    ("scope-text", _set("scope", "app.py")),
    ("scope-number", _set("scope", [1])),
    ("scope-nested", _set("scope", [["app.py"]])),
    ("scope-traversal", _set("scope", ["../outside.txt"])),
    ("scope-inner-traversal", _set("scope", ["lib/../../outside.txt"])),
    ("scope-absolute", _set("scope", ["/etc/passwd"])),
    ("scope-git", _set("scope", [".git/config"])),
    ("scope-git-case", _set("scope", [".GIT/config"])),
    ("scope-rig", _set("scope", [".rig/config"])),
    ("scope-rig-case", _set("scope", [".Rig/config"])),
    ("scope-directory", _set("scope", ["lib"])),
    ("scope-not-admitted", _set("scope", ["unadmitted.py"])),
    ("scope-glob", _set("scope", ["lib/*.py"])),
    ("scope-url", _set("scope", ["https://example.invalid/app.py"])),
    ("scope-nul", _set("scope", ["app\0.py"])),
    ("scope-empty-name", _set("scope", [""])),
    ("scope-long-name", _set("scope", ["n" * 5000])),
    ("scope-long-leaf", _set("scope", ["lib/" + "n" * 300])),
    ("scope-escaping-link", _set("scope", ["escape/outside.txt"])),
    ("verifier-unknown", _set("verifier_role", "worker")),
    ("verifier-list", _set("verifier_role", ["parent"])),
    ("verifier-independent", _set("verifier_role", "independent-review")),
    ("evidence-unknown", _set("evidence_type", "benchmark")),
    ("evidence-list", _set("evidence_type", ["check"])),
    ("evidence-mapping", _set("evidence_type", {"kind": "check"})),
    ("check-and-artifact", _both_kinds),
    ("measure-runs-zero", _measure_field("runs", 0)),
    ("measure-runs-bool", _measure_field("runs", True)),
    ("measure-source", _measure_field("metric", {"source": "cpu"})),
    ("measure-key-missing", _measure_field("metric", {"source": "stdout_json"})),
    ("measure-direction", _measure_field("direction", "faster")),
    ("measure-ratio-zero", _measure_field("threshold", {"kind": "ratio", "value": 0})),
    ("measure-value-nan", _measure_field("threshold", {"kind": "absolute", "value": float("nan")})),
    ("measure-unknown-key", _measure_field("shell", True)),
    ("measure-with-red-flag", _measure_with_red_flag),
    ("measure-stretch-weaker", _measure_field("stretch", {"kind": "ratio", "value": 1e-9})),
    ("measure-stretch-kind", _measure_field("stretch", {"kind": "percent", "value": 1})),
    ("expect-fail-false", _expect_fail(False)),
    ("expect-fail-text", _expect_fail("true")),
    ("expect-fail-on-review", _expect_fail_on_review),
    ("check-null", lambda rng, value: _row(rng, value).update(evidence_type="check", check=None, artifact_kind=None)),
    ("check-argv-empty", _check_field("argv", [])),
    ("check-argv-text", _check_field("argv", "python3 -c pass")),
    ("check-argv-number", _check_field("argv", [sys.executable, 1])),
    ("check-argv-blank-program", _check_field("argv", [""])),
    ("check-argv-nul", _check_field("argv", [sys.executable, "a\0b"])),
    ("check-argv-long", _check_field("argv", [sys.executable, "x" * 8193])),
    ("check-argv-many", _check_field("argv", [sys.executable] * 129)),
    ("check-id-space", _check_field("id", "bad id")),
    ("check-id-null", _check_field("id", None)),
    ("check-cwd-outside", _check_field("cwd", "..")),
    ("check-cwd-absolute", _check_field("cwd", "/")),
    ("check-cwd-missing", _check_field("cwd", "no-such-directory")),
    ("check-cwd-file", _check_field("cwd", "app.py")),
    ("check-cwd-git", _check_field("cwd", ".git")),
    ("check-cwd-number", _check_field("cwd", 5)),
    ("check-cwd-list", _check_field("cwd", ["."])),
    ("check-cwd-nul", _check_field("cwd", "a\0b")),
    ("check-cwd-long", _check_field("cwd", "d" * 5000)),
    ("conflicting-shared-check", _conflicting_shared_check),
    ("artifact-kind-missing", lambda rng, value: _row(rng, value).update(
        evidence_type="review_assertion", artifact_kind=None)),
]


def invalid_mutation(rng, value, index):
    """Return (name, contract) broken in exactly one way; cases cycle through every mutation."""
    name, apply = INVALID[index % len(INVALID)]
    value = copy.deepcopy(value)
    if name in {"check-null", "artifact-kind-missing"}:
        row = _row(rng, value)
        row.pop("check", None)
        row.pop("artifact_kind", None)
        if name == "check-null":
            row.update(evidence_type="check", check=None)
        else:
            row["evidence_type"] = "review_assertion"
        return name, value
    apply(rng, value)
    return name, value


def tree(root):
    """Every path under root with size, to prove an operation wrote nothing."""
    return sorted((str(path.relative_to(root)), path.lstat().st_size) for path in Path(root).rglob("*"))
