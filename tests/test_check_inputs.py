import json
import subprocess
import sys
from pathlib import Path

from olist_analytics.sources import SOURCES

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_inputs.py"


def test_checks_all_headers_before_import(tmp_path):
    command = [sys.executable, str(SCRIPT), "--raw-dir", str(tmp_path)]
    empty = subprocess.run(command, capture_output=True)
    assert empty.returncode == 1
    assert len(json.loads(empty.stdout)["errors"]) == len(SOURCES)
    for filename, columns in SOURCES.values():
        (tmp_path / filename).write_text(columns + "\n", encoding="utf-8-sig")
    assert json.loads(subprocess.check_output(command)) == {
        "files_checked": len(SOURCES), "valid": True, "errors": {}}
    filename, columns = SOURCES["orders"]
    (tmp_path / filename).write_text(columns + ",order_id\n")
    other, _ = SOURCES["payments"]
    (tmp_path / other).write_text("order_id\n")
    invalid = subprocess.run(command, capture_output=True)
    assert invalid.returncode == 1
    errors = json.loads(invalid.stdout)["errors"]
    assert set(errors) == {filename, other}
    assert "duplicate headers" in errors[filename]
    assert "missing columns" in errors[other]


def test_check_rows_handles_quoted_newlines_and_reports_all_files(tmp_path):
    command = [sys.executable, str(SCRIPT), "--raw-dir", str(tmp_path), "--check-rows"]
    for filename, columns in SOURCES.values():
        row = '"line 1,\nline 2"' + ",a" * columns.count(",")
        (tmp_path / filename).write_text(columns + "\n\n" + row + "\n", encoding="utf-8-sig")
    result = json.loads(subprocess.check_output(command))
    assert result["row_counts"] == {name: 1 for name, _ in SOURCES.values()}

    short, _ = SOURCES["orders"]
    with (tmp_path / short).open("a") as stream:
        stream.write("example_value\n")
    empty, columns = SOURCES["payments"]
    (tmp_path / empty).write_text(columns + "\n\n")
    broken, columns = SOURCES["reviews"]
    (tmp_path / broken).write_text(columns + '\n"unclosed\n')
    failure = subprocess.run(command, capture_output=True)
    assert failure.returncode == 1
    assert b"example_value" not in failure.stdout
    result = json.loads(failure.stdout)
    assert set(result["errors"]) == {short, empty, broken}
    assert "line 5" in result["errors"][short]
    assert "no data rows" in result["errors"][empty]
    assert len(result["row_counts"]) == len(SOURCES) - 3


def test_manifest_compares_bytes_and_rejects_ambiguous_sources(tmp_path):
    from olist_analytics.sources import sha256_file

    manifest = tmp_path / "source_manifest.json"
    command = [sys.executable, str(SCRIPT), "--raw-dir", str(tmp_path),
               "--manifest", str(manifest), "--check-rows"]
    files = []
    for filename, columns in SOURCES.values():
        path = tmp_path / filename
        path.write_text(columns + "\n" + "1," * columns.count(",") + "1\n")
        files.append({"filename": filename, "sha256": sha256_file(path).upper()})
    manifest.write_text(json.dumps({"files": files[::-1]}), encoding="utf-8-sig")
    result = json.loads(subprocess.check_output(command))
    assert result["valid"] and result["manifest_checked"]
    assert len(result["row_counts"]) == len(files)
    for file in files[:2]:
        path = tmp_path / file["filename"]
        path.write_bytes(path.read_bytes().replace(b"1,", b"2,"))
    changed = subprocess.run(command, capture_output=True)
    assert changed.returncode == 1
    assert json.loads(changed.stdout)["errors"] == {
        f["filename"]: "SHA-256 mismatch against source manifest" for f in files[:2]}
    for records in (None, files[:-1], files + files[:1], [dict(files[0], sha256="bad"), *files[1:]],
                    [dict(files[0], filename="../other"), *files[1:]]):
        manifest.write_text(json.dumps({"files": records}))
        failure = subprocess.run(command, capture_output=True)
        assert failure.returncode == 2 and b"Traceback" not in failure.stderr


def test_size_limit_precedes_csv_decode(tmp_path):
    command = [sys.executable, str(SCRIPT), "--raw-dir", str(tmp_path), "--check-rows",
               "--max-file-bytes"]
    for name, columns in SOURCES.values():
        (tmp_path / name).write_bytes(b"\xff" * 1025)
    result = subprocess.run([*command, "1024"], capture_output=True)
    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert len(payload["errors"]) == len(SOURCES)
    assert set(payload["errors"].values()) == {"file exceeds --max-file-bytes"}
    assert subprocess.run([*command, "0"], capture_output=True).returncode == 2


def test_profile_missing_uses_only_contract_fields_and_complete_files(tmp_path):
    command = [sys.executable, str(SCRIPT), "--raw-dir", str(tmp_path), "--profile-missing"]
    name, columns = SOURCES["category_translation"]
    first, second = columns.split(",")
    (tmp_path / name).write_text(
        f"{second},extra,{first}\nvalue,private, \n\n\"two\nlines\",private,ok\n,private,ok\n",
        encoding="utf-8")
    broken, columns = SOURCES["reviews"]
    (tmp_path / broken).write_text(columns + "\ninvalid\n")
    result = subprocess.run(command, capture_output=True)
    assert result.returncode == 1
    assert b"private" not in result.stdout
    report = json.loads(result.stdout)
    assert report["row_counts"] == {name: 3}
    assert report["missing_fields"] == {name: {
        first: {"empty": 1, "fraction": 1 / 3}, second: {"empty": 1, "fraction": 1 / 3}}}
    assert broken in report["errors"]
