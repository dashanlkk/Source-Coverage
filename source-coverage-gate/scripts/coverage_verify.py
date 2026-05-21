#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
from pathlib import Path
from typing import Any


def chunk_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8].upper()


def load_source_manifest(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    records: list[dict[str, Any]] = []
    malformed: list[str] = []
    if not path.exists():
        return records, [f"{path.as_posix()}: missing source.jsonl"]

    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            malformed.append(f"{path.name}:{line_number}: invalid JSON: {exc.msg}")
            continue
        required = {"id", "file", "kind", "line_start", "line_end", "hash", "text"}
        missing = sorted(required - set(record))
        if missing:
            malformed.append(f"{path.name}:{line_number}: missing fields: {', '.join(missing)}")
            continue
        records.append(record)
    return records, malformed


def validate_claim(value: Any) -> str | None:
    if not isinstance(value, dict):
        return "claim must be a JSON object"
    required = {"claim_id", "source_ids", "kind", "output_file", "output"}
    missing = sorted(required - set(value))
    if missing:
        return f"missing required fields: {', '.join(missing)}"
    for field in ("claim_id", "kind", "output_file", "output"):
        if not isinstance(value[field], str):
            return f"{field} must be a string"
    if "source_ids" not in value:
        return "missing required source_ids"
    source_ids = value["source_ids"]
    if not isinstance(source_ids, list) or not source_ids or not all(isinstance(item, str) for item in source_ids):
        return "source_ids must be a non-empty list of strings"
    return None


def load_claims(claims_dir: Path) -> tuple[list[str], list[str]]:
    claimed: list[str] = []
    malformed: list[str] = []
    if not claims_dir.exists():
        return claimed, []

    for claim_file in sorted(claims_dir.glob("*.jsonl")):
        for line_number, line in enumerate(claim_file.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                malformed.append(f"{claim_file.name}:{line_number}: invalid JSON: {exc.msg}")
                continue
            problem = validate_claim(value)
            if problem:
                malformed.append(f"{claim_file.name}:{line_number}: {problem}")
                continue
            claimed.extend(value["source_ids"])
    return claimed, malformed


def find_stale_chunks(records: list[dict[str, Any]], coverage_dir: Path) -> list[str]:
    stale: list[str] = []
    source_cache: dict[str, list[str] | None] = {}
    root = coverage_dir.resolve().parent

    for record in records:
        file_label = record["file"]
        if file_label not in source_cache:
            source_path = Path(file_label)
            if not source_path.is_absolute():
                source_path = root / source_path
            if not source_path.exists() or not source_path.is_file():
                source_cache[file_label] = None
            else:
                source_cache[file_label] = source_path.read_text(encoding="utf-8").splitlines(keepends=True)

        lines = source_cache[file_label]
        if lines is None:
            stale.append(f"{record['id']} (source file missing: {file_label})")
            continue

        start = int(record["line_start"]) - 1
        end = int(record["line_end"])
        current_text = "".join(lines[start:end])
        current_hash = chunk_hash(current_text)
        if current_hash != record["hash"]:
            stale.append(f"{record['id']} (expected {record['hash']}, current {current_hash})")

    return stale


def write_report(coverage_dir: Path, sections: dict[str, list[str]]) -> None:
    lines = ["# Source Coverage Report", ""]
    for title, items in sections.items():
        lines.extend([f"## {title}", ""])
        if items:
            lines.extend(f"- {item}" for item in items)
        else:
            lines.append("- None")
        lines.append("")
    (coverage_dir / "report.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify source coverage claims.")
    parser.add_argument("--coverage", default="coverage", help="Coverage directory")
    args = parser.parse_args()

    coverage_dir = Path(args.coverage)
    records, malformed_sources = load_source_manifest(coverage_dir / "source.jsonl")
    known_ids = [record["id"] for record in records]
    known_set = set(known_ids)

    claimed_ids, malformed_claims = load_claims(coverage_dir / "claims")
    claimed_set = set(claimed_ids)
    counts = collections.Counter(claimed_ids)

    missing = [source_id for source_id in known_ids if source_id not in claimed_set]
    unknown = [source_id for source_id in claimed_ids if source_id not in known_set]
    duplicates = [f"{source_id} ({count} claims)" for source_id, count in sorted(counts.items()) if count > 1]
    stale = find_stale_chunks(records, coverage_dir)

    sections = {
        "Missing source_ids": missing,
        "Unknown source_ids": unknown,
        "Duplicate source_ids": duplicates,
        "Stale source chunks": stale,
        "Malformed claims": malformed_sources + malformed_claims,
    }
    failed = any(sections.values())

    report = coverage_dir / "report.md"
    if failed:
        coverage_dir.mkdir(parents=True, exist_ok=True)
        write_report(coverage_dir, sections)
        print(f"FAIL {report.as_posix()}")
        return 1

    if report.exists():
        report.unlink()
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
