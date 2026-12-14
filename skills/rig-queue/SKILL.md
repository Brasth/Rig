---
name: queue
description: >
  Park a Rig work item in .rig/queue/. Use when the user types /queue, wants to
  enqueue work while a child is running, or asks to list/cancel the work queue.
  Does not spawn a child. Does not wait. Does not allow/deny.
user-invocable: true
disable-model-invocation: true
argument-hint: "[text|cancel <id>]"
---

# Rig queue

Park user work in `.rig/queue/`. This is **not** a spawn. This is **not** ASK. This is **not** child inbox.

Works in Grok, Codex, OpenCode, OMP, Pi, and agy. Same files for every parent.

**Claim, launch, drain, caps, and overlap rules** live in `.agents/skills/delegate-harness/SKILL.md` → references/queue.md and references/ownership.md. This skill covers parking only. When draining, prepare brief TEXT; MCP `rig_job_launch` creates `.rig/jobs/<id>/brief.md` (do not mkdir or write that path first).

## Do

- If the user passed text (and it is not `cancel …`): add it.
- If they passed `cancel <id>`: cancel that pending item.
- If they passed nothing: list pending + `live/max`.
- MCP: `rig_queue_add` / `rig_queue_list` / `rig_queue_cancel`. Do not shell `rig queue` when those tools are listed.
- Bash fallback if MCP is missing: `rig queue add "…"`, `rig queue list`, `rig queue cancel <id>`.
- After add, print the committed item ID/text **receipt** and stop. Do not collect a full QUEUE/HUD block before acknowledging it. Print the full queue only for an explicit list request.
- Optional MCP `idempotency_key` or CLI `--idempotency-key KEY` returns the existing item when the same logical submission is retried. Without a key, repeated text remains separate work.

## Do not

- Do not spawn a worker.
- Do not call `rig_job_wait`, allow, or deny.
- Do not encode `/queue` into `rig pick --case`.
- Do not spawn from `/queue` itself. Parking is this command. Drain is the parent on a **free** turn (see delegate-harness queue reference).

Provider hooks park `/queue` locally (Grok/Codex UserPromptSubmit, OpenCode plugin, OMP/Pi extensions). After `rig setup`, fully quit the parent once so hooks load. agy without UserPromptSubmit: `rig tui` `e` or `rig queue add`.

## Credentials (for parents draining later)

Claims return private credentials (`.rig/queue/credentials/<queue-id>.json`, mode 0600). Preserve `reservation_id`, `attempt_id`, `owner_token`, and initiating `owner_session`; never print tokens. CLI claims may need `--owner-pid` and `--owner-session` when auto-detection fails (`--owner-pid` for a known live ancestor). `rig_queue_unclaim` and `rig_queue_spawned` require exact matching credentials. Legacy items without credentials: parent-only `rig_job_reconcile` with explicit adopt/release — this parking skill never performs recovery or acceptance.

Bash claim example (MCP missing):

```bash
umask 077
rig queue claim <id> --worker grok --access write --files-json '["src/a.py"]' --owner-session "$RIG_OWNER_SESSION" --json > .rig/claim-response.json
```

The parking command itself stops after its receipt. Explicit cancellation never triggers automatic queue drain; parked items stay.