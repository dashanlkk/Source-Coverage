import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = REPO_ROOT / "source-coverage-gate"
CHUNKER = SKILL_ROOT / "scripts" / "coverage_chunker.py"
VERIFIER = SKILL_ROOT / "scripts" / "coverage_verify.py"


def run_cmd(args, cwd):
    return subprocess.run(
        [sys.executable, *map(str, args)],
        cwd=cwd,
        text=True,
        capture_output=True,
    )


def write_claim(path, claim_id, source_ids):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "claim_id": claim_id,
                "source_ids": source_ids,
                "kind": "translation",
                "output_file": "src/foo.rs",
                "output": f"processed {claim_id}",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def claim_value(claim_id, source_ids):
    return {
        "claim_id": claim_id,
        "source_ids": source_ids,
        "kind": "translation",
        "output_file": "src/foo.rs",
        "output": f"processed {claim_id}",
    }


def test_chunker_creates_source_manifest_and_chunk_files(tmp_path):
    source = tmp_path / "src" / "foo.cpp"
    source.parent.mkdir()
    source.write_text("l1\nl2\nl3\nl4\nl5\n", encoding="utf-8")

    result = run_cmd([CHUNKER, "src/foo.cpp", "--out", "coverage", "--max-lines", "2"], tmp_path)

    assert result.returncode == 0, result.stderr
    manifest = read_jsonl(tmp_path / "coverage" / "source.jsonl")
    assert [item["line_start"] for item in manifest] == [1, 3, 5]
    assert [item["line_end"] for item in manifest] == [2, 4, 5]
    assert all(item["kind"] == "chunk" for item in manifest)
    assert all(item["file"] == "src/foo.cpp" for item in manifest)
    assert all(item["id"].startswith(f"src/foo.cpp:chunk:{index:04d}#") for index, item in enumerate(manifest, 1))

    first_chunk = json.loads((tmp_path / "coverage" / "chunks" / "0001.json").read_text(encoding="utf-8"))
    assert first_chunk == manifest[0]
    assert first_chunk["text"] == "l1\nl2\n"
    assert len(first_chunk["hash"]) == 8


def test_verifier_passes_when_every_source_id_is_claimed_once(tmp_path):
    source = tmp_path / "src" / "foo.cpp"
    source.parent.mkdir()
    source.write_text("a\nb\nc\n", encoding="utf-8")
    assert run_cmd([CHUNKER, "src/foo.cpp", "--out", "coverage", "--max-lines", "1"], tmp_path).returncode == 0
    source_ids = [item["id"] for item in read_jsonl(tmp_path / "coverage" / "source.jsonl")]
    for index, source_id in enumerate(source_ids, 1):
        write_claim(tmp_path / "coverage" / "claims" / f"{index:04d}.jsonl", f"{index:04d}", [source_id])

    result = run_cmd([VERIFIER, "--coverage", "coverage"], tmp_path)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "PASS"
    assert not (tmp_path / "coverage" / "report.md").exists()


def test_verifier_reports_missing_unknown_duplicate_and_malformed_claims(tmp_path):
    source = tmp_path / "src" / "foo.cpp"
    source.parent.mkdir()
    source.write_text("a\nb\n", encoding="utf-8")
    assert run_cmd([CHUNKER, "src/foo.cpp", "--out", "coverage", "--max-lines", "1"], tmp_path).returncode == 0
    source_ids = [item["id"] for item in read_jsonl(tmp_path / "coverage" / "source.jsonl")]
    claims = tmp_path / "coverage" / "claims"
    claims.mkdir()
    (claims / "0001.jsonl").write_text(
        "\n".join(
            [
                json.dumps(claim_value("0001", [source_ids[0]])),
                json.dumps(claim_value("0002", [source_ids[0]])),
                json.dumps(claim_value("0003", ["src/foo.cpp:chunk:9999#DEADBEEF"])),
                "{not json",
                json.dumps({"claim_id": "0004", "kind": "translation"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = run_cmd([VERIFIER, "--coverage", "coverage"], tmp_path)

    assert result.returncode == 1
    report = (tmp_path / "coverage" / "report.md").read_text(encoding="utf-8")
    assert "Missing source_ids" in report
    assert source_ids[1] in report
    assert "Unknown source_ids" in report
    assert "src/foo.cpp:chunk:9999#DEADBEEF" in report
    assert "Duplicate source_ids" in report
    assert source_ids[0] in report
    assert "Malformed claims" in report
    assert "0001.jsonl:4" in report
    assert "missing required fields: output, output_file, source_ids" in report


def test_verifier_reports_stale_source_chunks_when_source_file_changes(tmp_path):
    source = tmp_path / "src" / "foo.cpp"
    source.parent.mkdir()
    source.write_text("before\n", encoding="utf-8")
    assert run_cmd([CHUNKER, "src/foo.cpp", "--out", "coverage", "--max-lines", "1"], tmp_path).returncode == 0
    source_id = read_jsonl(tmp_path / "coverage" / "source.jsonl")[0]["id"]
    write_claim(tmp_path / "coverage" / "claims" / "0001.jsonl", "0001", [source_id])
    source.write_text("after\n", encoding="utf-8")

    result = run_cmd([VERIFIER, "--coverage", "coverage"], tmp_path)

    assert result.returncode == 1
    report = (tmp_path / "coverage" / "report.md").read_text(encoding="utf-8")
    assert "Stale source chunks" in report
    assert source_id in report
