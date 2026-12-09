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
