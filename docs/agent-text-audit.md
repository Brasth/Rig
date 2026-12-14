# Agent-facing text audit

This document records the poteto-style audit of unstructured agent instructions in
Rig. Regenerate byte counts with:

```sh
python3 scripts/agent_text_inventory.py
python3 scripts/agent_text_inventory.py --json
```

Ablation harness (pre-registered prune rule, A/B/C worktrees):

```sh
python3 scripts/agent_text_ablation.py show-rule
python3 scripts/agent_text_ablation.py prepare --output /tmp/rig-ablation
```

## What is already executable (keep prose thin)

| Claim family | Enforcement |
| --- | --- |
| Child MCP handshake | `scripts/child_mcp.py` `require_inbox` / `require_success`; exact `child MCP handshake missing` |
| Child tool surface (8 tools) | `scripts/mcp_tools/schemas.py` `CHILD_TOOL_ORDER`; `rig_mcp.listed_tools()` |
| Parent MCP profile default `core` | `DEFAULT_TOOL_PROFILE`, `CORE_EXCLUDED_TOOLS`, `tests/test_mcp_profiles.py` |
| Accept when tests changed | `scripts/verification.py` `test_files_changed` + change-evidence paths |
| Worker preamble | `scripts/worker_brief.py`; `detect-binaries.sh` and `run-worker.sh` load it |
| Generated protocol drift | `scripts/generate_protocol.py --check`; `tests/test_generated_protocol.py` |
| Migration / invariant phrases | `tests/fixtures/protocol-invariants.json`, `protocol-migration.json` |
| MCP tool names in guidance | `tests/test_generated_protocol.py`, `tests/test_protocol_docs.py` |

## Checklist (this audit)

- [x] Single canonical worker preamble (`worker_brief.py`; shell adapters source it)
- [x] Shrink `skills/rig-jobs/SKILL.md` to inspection/reporting; delegate protocol to `delegate-harness`
- [x] Shrink `skills/rig-queue/SKILL.md` to parking; delegate drain to `delegate-harness` references
- [x] `scripts/agent_text_inventory.py` for byte inventory and coarse classification
- [x] `scripts/agent_text_ablation.py` with pre-registered prune rule and A/B/C worktree prep
- [x] `tests/test_agent_text_audit.py` for preamble sync, child-tool prose, slash-skill budgets
- [ ] Blinded ablation eval with 3 replicates × 3 conditions (not run in the audit PR; harness only)

## Byte totals (run inventory for current numbers)

Slash-command skills (UTF-8 bytes):

| Surface | Before | After |
| --- | ---: | ---: |
| `skills/rig-jobs/SKILL.md` | 11,984 | 3,543 |
| `skills/rig-queue/SKILL.md` | 6,582 | 3,086 |
| Both slash skills | 18,566 | 6,629 |

Full inventory total (31 agent-facing paths): ~216 KiB — run `agent_text_inventory.py` after edits. Budget tests cap each slash skill under 4,500 bytes.

`docs/agent-protocol.md` remains the maintained policy source (~73 KiB). Discovery
files (`AGENTS.md` + delegate bootstrap) stay under the budgets in
`tests/test_generated_protocol.py`. Topic references stay mandatory via the
bootstrap link closure; do not delete references without an ablation pass.

## Remaining recommendations

- Run `agent_text_ablation.py prepare` and execute blinded tasks per condition; apply
  the prune rule before dropping any topic reference files.
- When release notes and `harness.toml` templates still say MCP profile default `full`,
  align docs with `DEFAULT_TOOL_PROFILE = "core"` or document intentional template lag.
- Consider generating launching preamble text from `worker_brief.PREAMBLE` inside
  `generate_protocol.py` to remove the paraphrase in `docs/agent-protocol.md`.
- Human-facing `docs/usage.md` duplicates much protocol text by design for operators;
  treat it as non-agent context unless an agent explicitly opens it.