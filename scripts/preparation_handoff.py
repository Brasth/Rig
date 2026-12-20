"""Structured parent handoff: optional findings, decisions, changes and readiness.

Pure data validation and rendering. No repository discovery, execution,
admission, routing, or authority. Callers supply file existence facts.
"""
from __future__ import annotations

import json
import re
import shlex

import context_packages as context
import worker_brief

LEVELS = ("low", "medium", "high")
FINDING_STATUSES = ("verified", "hypothesis")
MAX_ROWS = 32
MAX_CHANGES = 256
MAX_EVIDENCE = 8
_LOCATION = {"type": "object", "additionalProperties": False, "required": ["path"], "properties": {
    "path": {"type": "string", "maxLength": 512},
    "symbol": {"type": "string", "maxLength": 256},
    "line": {"type": "integer", "minimum": 1}}}
SCHEMA = {
    "findings": {"type": "array", "maxItems": MAX_ROWS, "items": {
        "type": "object", "additionalProperties": False, "required": ["statement", "status"],
        "properties": {"statement": {"type": "string", "maxLength": 2048},
                       "status": {"enum": list(FINDING_STATUSES)},
                       "evidence": {"type": "array", "maxItems": MAX_EVIDENCE, "items": _LOCATION},
                       "id": {"type": "string", "description": "Optional name a decision's based_on can refer to."},
                       "probe": {"type": "object", "additionalProperties": False, "required": ["argv"],
                                 "description": "Exact read-only command whose exit status confirms the statement. Run it with rig_task_probe; rig_task_prepare never executes it.",
                                 "properties": {"argv": {"type": "array", "minItems": 1, "maxItems": 128, "items": {"type": "string"}},
                                                "cwd": {"type": "string"},
                                                "expect_exit": {"type": "integer", "minimum": 0, "maximum": 255}}},
                       "probe_receipt": {"type": "string", "description": "Receipt ID returned by rig_task_probe for this exact probe and evidence."}}}},
    "decisions": {"type": "array", "maxItems": MAX_ROWS, "items": {
        "type": "object", "additionalProperties": False, "required": ["choice", "reason"],
        "properties": {"choice": {"type": "string", "maxLength": 2048},
                       "reason": {"type": "string", "maxLength": 2048},
                       "based_on": {"type": "array", "maxItems": MAX_ROWS, "items": {"type": "string"},
                                    "description": "IDs of the findings this decision depends on."}}}},
    "changes": {"type": "array", "maxItems": MAX_CHANGES, "items": {
        "type": "object", "additionalProperties": False, "required": ["path", "change"],
        "properties": {"path": {"type": "string", "maxLength": 512},
                       "symbol": {"type": "string", "maxLength": 256},
                       "change": {"type": "string", "maxLength": 2048}}}},
    "reading_order": {"type": "array", "maxItems": MAX_ROWS, "items": {
        "type": "object", "additionalProperties": False, "required": ["path", "reason"],
        "properties": {"path": {"type": "string", "maxLength": 512},
                       "symbol": {"type": "string", "maxLength": 256},
                       "reason": {"type": "string", "maxLength": 512}}}},
    "unknowns": {"type": "array", "maxItems": MAX_ROWS, "items": {"type": "string", "maxLength": 2048}},
    "remaining_work": {"enum": list(LEVELS),
                       "description": "Parent estimate of work left after these findings: low|medium|high."},
}
FIELDS = tuple(SCHEMA)
ESCALATION = (
    "Use the findings above as the starting point. Read the affected code and validate each assumption "
    "before editing; treat hypotheses as unconfirmed. If the code contradicts a finding or needed data is "
    "missing, broaden reading only within the admitted files and references. Report contradictions, scope "
    "or contract problems through rig_job_coordination_request (or rig_job_ask) and stop that part. "
    "Do not re-route yourself, expand scope, retry, or cancel work."
)


def _text(value, label, limit=2048):
    return context._text(value, label, limit).strip()


def _symbol(value):
    symbol = _text(value, "symbol", 256)
    if "\n" in symbol or "\r" in symbol:
        raise ValueError("symbol must be a single line")
    return symbol


def _path(value, label, writers):
    # Writer files are already literal admitted paths; other paths use context screening.
    if isinstance(value, str) and value in writers:
        return value
    path = context._relative(value)
    context._scan(path, label)
    return path


def _name(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}", value):
        raise ValueError(f"{label} must be a simple nonempty name")
    return value


def _probe(value):
    context._object(value, {"argv", "cwd", "expect_exit"}, "finding probe", {"argv"})
    argv = value["argv"]
    if (not isinstance(argv, list) or not 1 <= len(argv) <= 128 or not argv[0]
            or any(not isinstance(arg, str) or len(arg) > 8192 or "\0" in arg for arg in argv)):
        raise ValueError("probe argv must be a bounded nonempty string array")
    for arg in argv:
        context._text(arg, "probe argument", 8192, allow_blank=True)
    cwd = value.get("cwd", ".")
    if cwd != "." and (not isinstance(cwd, str) or not cwd or len(cwd) > 512 or cwd.startswith("/") or "\\" in cwd
                       or any(ord(char) < 32 or ord(char) == 127 for char in cwd)
                       or any(part in {"", ".", ".."} for part in cwd.split("/"))
                       or cwd.split("/")[0].casefold() in {".git", ".rig"}):
        raise ValueError("probe cwd must be a literal repository-relative directory")
    expected = value.get("expect_exit", 0)
    if type(expected) is not int or not 0 <= expected <= 255:
        raise ValueError("probe expect_exit must be an integer from 0 to 255")
    return {"argv": list(argv), "cwd": cwd, "expect_exit": expected}


def _rows(value, label, limit=MAX_ROWS):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"{label} must be a list of at most {limit} entries")
    return value


def normalize(value, writer_files):
    """Validate optional structured fields. Absent fields stay absent; [] stays explicit."""
    out = {}
    writers = set(writer_files)
    if "findings" in value:
        findings, finding_ids = [], set()
        for row in _rows(value["findings"], "findings"):
            context._object(row, {"statement", "status", "evidence", "id", "probe", "probe_receipt"},
                            "finding", {"statement", "status"})
            status = row["status"]
            if status not in FINDING_STATUSES:
                raise ValueError("finding status must be verified|hypothesis")
            evidence = []
            for item in _rows(row.get("evidence", []), "finding evidence", MAX_EVIDENCE):
                context._object(item, {"path", "symbol", "line"}, "evidence location", {"path"})
                location = {"path": _path(item["path"], "evidence path", writers)}
                if "symbol" in item:
                    location["symbol"] = _symbol(item["symbol"])
                if "line" in item:
                    if type(item["line"]) is not int or item["line"] < 1:
                        raise ValueError("evidence line must be a positive integer")
                    location["line"] = item["line"]
                evidence.append(location)
            if status == "verified" and not evidence:
                raise ValueError("verified findings require evidence locations")
            finding = {"statement": _text(row["statement"], "finding"), "status": status, "evidence": evidence}
            # Optional fields are omitted when absent, so older preparations keep their fingerprints.
            if "id" in row:
                finding["id"] = _name(row["id"], "finding id")
                if finding["id"] in finding_ids:
                    raise ValueError("finding ids must be unique")
                finding_ids.add(finding["id"])
            if "probe" in row:
                finding["probe"] = _probe(row["probe"])
            if "probe_receipt" in row:
                receipt = row["probe_receipt"]
                if not isinstance(receipt, str) or not re.fullmatch(r"[a-f0-9]{64}", receipt):
                    raise ValueError("probe_receipt must be the receipt ID returned by rig_task_probe")
                if "probe" not in finding or status != "verified":
                    raise ValueError("probe_receipt requires a verified finding with a probe")
                finding["probe_receipt"] = receipt
            findings.append(finding)
        out["findings"] = findings
    if "decisions" in value:
        decisions = []
        for row in _rows(value["decisions"], "decisions"):
            context._object(row, {"choice", "reason", "based_on"}, "decision", {"choice", "reason"})
            decision = {"choice": _text(row["choice"], "decision"),
                        "reason": _text(row["reason"], "decision reason")}
            if "based_on" in row:
                known = {item["id"] for item in out.get("findings", []) if "id" in item}
                based = [_name(item, "based_on finding id") for item in _rows(row["based_on"], "based_on")]
                if len(set(based)) != len(based) or not set(based) <= known:
                    raise ValueError("based_on must list distinct ids of declared findings")
                decision["based_on"] = based
            decisions.append(decision)
        out["decisions"] = decisions
    if "changes" in value:
        changes = []
        for row in _rows(value["changes"], "changes", MAX_CHANGES):
            context._object(row, {"path", "symbol", "change"}, "change", {"path", "change"})
            path = row["path"]
            if not isinstance(path, str) or path not in writers:
                raise ValueError("changes must name declared writer files")
            entry = {"path": path}
            if "symbol" in row:
                entry["symbol"] = _symbol(row["symbol"])
            entry["change"] = _text(row["change"], "intended change")
            changes.append(entry)
        out["changes"] = changes
    if "reading_order" in value:
        reading = []
        for row in _rows(value["reading_order"], "reading_order"):
            context._object(row, {"path", "symbol", "reason"}, "reading entry", {"path", "reason"})
            path = _path(row["path"], "reading path", writers)
            entry = {"path": path}
            if "symbol" in row:
                entry["symbol"] = _symbol(row["symbol"])
            entry["reason"] = _text(row["reason"], "reading reason", 512)
            reading.append(entry)
        out["reading_order"] = reading
    if "unknowns" in value:
        out["unknowns"] = [_text(item, "unknown") for item in _rows(value["unknowns"], "unknowns")]
    if "remaining_work" in value:
        if value["remaining_work"] not in LEVELS:
            raise ValueError("remaining_work must be low|medium|high")
        out["remaining_work"] = value["remaining_work"]
    return out


def evidence_paths(draft):
    """Non-writer repository paths whose bytes the handoff relies upon."""
    paths = {row["path"] for row in draft.get("references", [])}
    for finding in draft.get("findings", []):
        paths.update(item["path"] for item in finding["evidence"])
    paths.update(row["path"] for row in draft.get("reading_order", []))
    return sorted(paths - set(draft.get("files", [])))


def readiness(draft, *, ready, existing):
    """Execution readiness gaps. `existing` is the set of present writer files."""
    gaps = []
    findings = draft.get("findings", [])
    for row in findings:
        if "probe" in row and "probe_receipt" not in row:
            gaps.append({"code": "finding-unprobed",
                         "message": f"Run rig_task_probe for the finding: {row['statement'][:120]}"})
    hypotheses = {row["id"] for row in findings if "id" in row and row["status"] != "verified"}
    for row in draft.get("decisions", []):
        for ident in row.get("based_on", []):
            if ident in hypotheses:
                gaps.append({"code": "hypothesis-unverified",
                             "message": f"Decision '{row['choice'][:80]}' rests on unverified finding {ident}."})
    if not ready:
        gaps.append({"code": "draft-not-ready", "message": "Resolve the unresolved draft items first."})
    changed = {row["path"] for row in draft.get("changes", [])}
    for path in draft.get("files", []):
        if path not in changed:
            gaps.append({"code": "change-missing", "message": f"Describe the intended change for {path}."})
    read = {row["path"] for row in draft.get("reading_order", [])}
    for path in draft.get("files", []):
        if path in existing and path not in read:
            gaps.append({"code": "entrypoint-missing",
                         "message": f"Add {path} to reading_order with its entrypoint or symbol."})
    if "decisions" not in draft:
        gaps.append({"code": "decisions-missing",
                     "message": "State decisions, or decisions: [] when no decision is needed."})
    if "unknowns" not in draft:
        gaps.append({"code": "unknowns-missing", "message": "State unknowns: [] once nothing remains unknown."})
    elif draft["unknowns"]:
        gaps.append({"code": "unknowns-open", "message": "Resolve the listed unknowns before low-effort execution."})
    if not draft.get("checks") and not draft.get("manual_criteria") and not draft.get("measurements"):
        gaps.append({"code": "acceptance-missing", "message": "Supply exact checks or manual acceptance criteria."})
    return not gaps, gaps


def _location(row):
    text = row["path"]
    if row.get("line"):
        text += f":{row['line']}"
    if row.get("symbol"):
        text += f" ({row['symbol']})"
    return text


def measurement_requirement(measure):
    """One sentence stating what a measure must show, derived only from the contract fields."""
    metric = measure["metric"]
    what = "wall time in ms" if metric["source"] == "wall_time_ms" else f"'{metric['key']}'"
    direction = measure["direction"]

    def bound(value):
        if value["kind"] == "ratio":
            return f"at least {value['value']:g}x {direction} than before the work"
        return f"at {'most' if direction == 'lower' else 'least'} {value['value']:g}"

    required = f"Median {what} over {measure['runs']} run(s) must be {bound(measure['threshold'])}."
    if "stretch" not in measure:
        return required
    # Aim high, accept on the floor: both numbers come from the contract, so they cannot disagree with it.
    return f"Target: {bound(measure['stretch'])}. Required for acceptance: {required}"


def render(draft):
    """Readable worker brief. Deterministic for identical normalized drafts."""
    out = ["## Goal", draft["task"]]
    if draft.get("findings"):
        out += ["", "## Findings"]
        for row in draft["findings"]:
            label = "hypothesis - validate before relying on it"
            if row["status"] == "verified":
                # "probed" means a command was executed and its receipt was valid when this brief was prepared.
                label = ("verified, probed" if "probe_receipt" in row
                         else "verified, probe not run" if "probe" in row else "verified")
            out.append(f"- [{label}] {row['statement']}")
            if row["evidence"]:
                out.append("  Evidence: " + "; ".join(_location(item) for item in row["evidence"]))
    if "decisions" in draft:
        out += ["", "## Decisions"]
        out += [f"- {row['choice']} (reason: {row['reason']})" for row in draft["decisions"]] or [
            "- No design decision is required."]
    if draft.get("changes"):
        out += ["", "## Changes"]
        for row in draft["changes"]:
            target = row["path"] + (f" [{row['symbol']}]" if row.get("symbol") else "")
            out.append(f"- {target}: {row['change']}")
    if draft.get("reading_order"):
        out += ["", "## Reading order"]
        for index, row in enumerate(draft["reading_order"], 1):
            target = row["path"] + (f" [{row['symbol']}]" if row.get("symbol") else "")
            out.append(f"{index}. {target} - {row['reason']}")
    out += ["", "## Boundaries", "Files to modify: " + (", ".join(draft["files"]) or "(none selected)")]
    for label, key in (("Constraint", "constraints"), ("Do not change", "exclusions")):
        out += [f"- {label}: {item}" for item in draft.get(key, [])]
    if "unknowns" in draft:
        out += [f"- Unknown: {item}" for item in draft["unknowns"]] or ["- Unknowns: none declared."]
    if draft.get("remaining_work"):
        out.append(f"- Parent estimate of remaining work: {draft['remaining_work']}")
    if draft.get("checks") or draft.get("manual_criteria") or draft.get("measurements"):
        out += ["", "## Acceptance"]
        for check in draft.get("checks", []):
            out.append(f"- Required check {check['id']}: {shlex.join(check['argv'])}")
            out.append(f"  argv={json.dumps(check['argv'], ensure_ascii=False)} cwd={json.dumps(check['cwd'])}")
        for measure in draft.get("measurements", []):
            out.append(f"- Required measurement {measure['id']}: {shlex.join(measure['argv'])}")
            out.append("  " + measurement_requirement(measure))
        out += [f"- Manual: {item}" for item in draft.get("manual_criteria", [])]
    out += ["", "## Escalation", ESCALATION]
    return worker_brief.with_preamble("\n".join(out), constraints=draft.get("constraints"))
