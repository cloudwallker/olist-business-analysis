"""Check all seven Olist CSV headers before building the warehouse."""
import argparse
import csv
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from olist_analytics.sources import SOURCES, sha256_file, source_header


def count_records(path, headers, profile=None):
    """Stream logical CSV rows without including cell contents in diagnostics."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != headers:
            raise ValueError("header changed during validation")
        count = 0
        missing = [0] * len(headers) if profile is not None else None
        for row in reader:
            if not row:
                continue
            if len(row) != len(headers):
                raise ValueError(
                    f"record ending at line {reader.line_num} has {len(row)} fields, "
                    f"expected {len(headers)}"
                )
            if missing is not None:
                for index, cell in enumerate(row):
                    if not cell.strip():
                        missing[index] += 1
            count += 1
        if not count:
            raise ValueError("no data rows")
        if profile is not None:
            profile.update({column: {"empty": missing[i], "fraction": missing[i] / count}
                            for i, column in enumerate(headers) if column in profile})
        return count


def expected_hashes(path):
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    entries = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(entries, list):
        raise ValueError("expected a source manifest with a files list")
    filenames = {filename for filename, _ in SOURCES.values()}
    hashes = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("expected file records")
        name, digest = entry.get("filename"), entry.get("sha256")
        if not isinstance(name, str) or name not in filenames or name in hashes:
            raise ValueError("unexpected or duplicate filename")
        if not isinstance(digest, str) or not re.fullmatch("[a-fA-F0-9]{64}", digest):
            raise ValueError(f"invalid SHA-256 for {name}")
        hashes[name] = digest.lower()
    if hashes.keys() != filenames:
        raise ValueError("missing source files in manifest")
    return hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--check-rows", action="store_true",
                        help="also check quoting, record widths and nonempty data")
    parser.add_argument("--manifest", type=Path,
                        help="compare file contents to a prior build's source_manifest.json")
    parser.add_argument("--max-file-bytes", type=int, help="reject oversized CSVs before reading or hashing")
    parser.add_argument("--profile-missing", action="store_true",
                        help="stream rows and count blank fields for each expected column")
    args = parser.parse_args()
    profiles = {}
    if args.profile_missing:
        args.check_rows = True
    if args.max_file_bytes is not None and args.max_file_bytes < 1:
        parser.error("--max-file-bytes must be positive")
    try:
        expected = expected_hashes(args.manifest) if args.manifest else None
    except (ValueError, OSError) as exc:
        parser.error(f"cannot verify manifest: {exc}")
    errors, counts = {}, {}
    for filename, required in SOURCES.values():
        try:
            path = args.raw_dir / filename
            if args.max_file_bytes is not None and path.stat().st_size > args.max_file_bytes:
                raise ValueError("file exceeds --max-file-bytes")
            headers = source_header(path, required)
            if expected and sha256_file(path) != expected[filename]:
                raise ValueError("SHA-256 mismatch against source manifest")
            if args.check_rows:
                profile = dict.fromkeys(required.split(",")) if args.profile_missing else None
                counts[filename] = count_records(path, headers, profile)
                if profile is not None:
                    profiles[filename] = profile
        except (ValueError, csv.Error, OSError) as exc:
            errors[filename] = str(exc)
    result = {"files_checked": len(SOURCES), "valid": not errors, "errors": errors}
    if expected:
        result["manifest_checked"] = True
    if args.check_rows:
        result["row_counts"] = counts
    if args.profile_missing:
        result["missing_fields"] = profiles
    print(json.dumps(result, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
