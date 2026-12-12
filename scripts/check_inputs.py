"""Check all seven Olist CSV headers before building the warehouse."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from olist_analytics.sources import SOURCES, source_header


def count_records(path, headers):
    """Stream logical CSV rows without including cell contents in diagnostics."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != headers:
            raise ValueError("header changed during validation")
        count = 0
        for row in reader:
            if not row:
                continue
            if len(row) != len(headers):
                raise ValueError(
                    f"record ending at line {reader.line_num} has {len(row)} fields, "
                    f"expected {len(headers)}"
                )
            count += 1
        if not count:
            raise ValueError("no data rows")
        return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--check-rows", action="store_true",
                        help="also check quoting, record widths and nonempty data")
    args = parser.parse_args()
    errors, counts = {}, {}
    for filename, required in SOURCES.values():
        try:
            path = args.raw_dir / filename
            headers = source_header(path, required)
            if args.check_rows:
                counts[filename] = count_records(path, headers)
        except (ValueError, csv.Error, OSError) as exc:
            errors[filename] = str(exc)
    result = {"files_checked": len(SOURCES), "valid": not errors, "errors": errors}
    if args.check_rows:
        result["row_counts"] = counts
    print(json.dumps(result, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
