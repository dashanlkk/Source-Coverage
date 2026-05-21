# Claim Schema

Each claim is one JSON object on one line in `coverage/claims/*.jsonl`.

Required fields:

```json
{
  "claim_id": "0001",
  "source_ids": ["src/foo.cpp:chunk:0001#A91K2F3B"],
  "kind": "translation",
  "output_file": "src/foo.rs",
  "output": "translated Rust code here"
}
```

Rules:

- `source_ids` is required and must be a non-empty array of exact chunk ids from `coverage/source.jsonl`.
- A chunk is complete only when its exact `source_id` appears in exactly one valid claim.
- Do not invent ids. Use the `id` field from the chunk JSON.
- Do not reuse a `source_id` in multiple claims.
- If a source file changes after `prepare`, rerun `coverage_chunker.py` before continuing.
- `coverage_verify.py` does not judge output quality. It only proves coverage bookkeeping.
