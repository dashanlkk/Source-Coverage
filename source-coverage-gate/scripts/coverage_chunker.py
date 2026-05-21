#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path


def stable_file_label(path: Path, cwd: Path) -> str:
    try:
        label = path.resolve().relative_to(cwd.resolve())
    except ValueError:
        label = path
    return label.as_posix()


def chunk_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8].upper()


def clear_json_files(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for item in path.glob("*.json"):
        item.unlink()


def build_chunks(source: Path, file_label: str, max_lines: int) -> list[dict]:
    lines = source.read_text(encoding="utf-8").splitlines(keepends=True)
    chunks = []
    for index, start in enumerate(range(0, len(lines), max_lines), 1):
        text = "".join(lines[start : start + max_lines])
        digest = chunk_hash(text)
        chunk = {
            "id": f"{file_label}:chunk:{index:04d}#{digest}",
            "file": file_label,
            "kind": "chunk",
            "line_start": start + 1,
            "line_end": min(start + max_lines, len(lines)),
            "hash": digest,
            "text": text,
        }
        chunks.append(chunk)
    return chunks


def main() -> int:
    parser = argparse.ArgumentParser(description="Split a source file into coverage chunks.")
    parser.add_argument("source_file", help="Source file to chunk")
    parser.add_argument("--out", default="coverage", help="Coverage output directory")
    parser.add_argument("--max-lines", type=int, default=120, help="Maximum source lines per chunk")
    args = parser.parse_args()

    if args.max_lines < 1:
        parser.error("--max-lines must be >= 1")

    source = Path(args.source_file)
    if not source.exists() or not source.is_file():
        parser.error(f"source file not found: {source}")

    coverage_dir = Path(args.out)
    chunks_dir = coverage_dir / "chunks"
    coverage_dir.mkdir(parents=True, exist_ok=True)
    clear_json_files(chunks_dir)

    report = coverage_dir / "report.md"
    if report.exists():
        report.unlink()

    file_label = stable_file_label(source, Path.cwd())
    chunks = build_chunks(source, file_label, args.max_lines)

    source_jsonl = coverage_dir / "source.jsonl"
    with source_jsonl.open("w", encoding="utf-8", newline="\n") as manifest:
        for index, chunk in enumerate(chunks, 1):
            (chunks_dir / f"{index:04d}.json").write_text(
                json.dumps(chunk, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            manifest.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    print(f"Wrote {len(chunks)} chunks to {coverage_dir.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
