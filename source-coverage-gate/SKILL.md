---
name: source-coverage-gate
description: Use when processing long source files or documents where missed chunks are unacceptable, including C++ to Rust migration, translation, code review, audit, and test generation tasks that need deterministic source coverage evidence.
---

# Source Coverage Gate

## Overview

Use this skill to prove that every prepared source chunk was handled at least once and exactly once. It verifies coverage bookkeeping only; it does not judge translation, review, or generated-output quality.

## Required Workflow

1. Run `scripts/coverage_chunker.py` before handling a long file.
2. Process one chunk file at a time from `coverage/chunks/*.json`.
3. Emit one claim per processed chunk into `coverage/claims/*.jsonl`.
4. Run `scripts/coverage_verify.py --coverage coverage`.
5. Treat the task as incomplete unless the verifier prints `PASS`.

```bash
# prepare
python source-coverage-gate/scripts/coverage_chunker.py src/foo.cpp --out coverage --max-lines 120
```

```json
{
  "claim_id": "0001",
  "source_ids": ["src/foo.cpp:chunk:0001#A91K2F3B"],
  "kind": "translation",
  "output_file": "src/foo.rs",
  "output": "translated Rust code here"
}
```

```bash
# verify
python source-coverage-gate/scripts/coverage_verify.py --coverage coverage
```

## Hard Rules

- Do not read or process the full long file in one pass after chunking.
- Process exactly one chunk at a time unless the user explicitly changes the coverage protocol.
- Every completion output for a chunk must include a claim with exact `source_ids`.
- Outputs without `source_ids` do not count as completed source coverage.
- Do not claim completion from memory or narrative status. Run the verifier.
- If the verifier fails, rework only the source ids listed in `coverage/report.md`.

## Defaults

- Code migration: `--max-lines 120`
- Small model or complex code: `--max-lines 60`
- Large model or ordinary code: `--max-lines 150` to `--max-lines 200`

## Files

`scripts/coverage_chunker.py` writes:

```text
coverage/source.jsonl
coverage/chunks/0001.json
coverage/chunks/0002.json
```

`scripts/coverage_verify.py` reads:

```text
coverage/source.jsonl
coverage/claims/*.jsonl
```

On failure it writes `coverage/report.md` with:

- Missing source_ids
- Unknown source_ids
- Duplicate source_ids
- Stale source chunks
- Malformed claims

Read `references/claim-schema.md` when writing or debugging claim files.

## Out of Scope

No Trellis integration, MCP server, database, AST parser, tree-sitter, multi-agent scheduler, or automatic compile-error repair in MVP v1.
