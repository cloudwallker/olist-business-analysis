"""Check all seven Olist CSV headers before building the warehouse."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from olist_analytics.sources import SOURCES, source_header


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    args = parser.parse_args()
    errors = {}
    for filename, required in SOURCES.values():
        try:
            source_header(args.raw_dir / filename, required)
        except (ValueError, csv.Error, OSError) as exc:
            errors[filename] = str(exc)
    print(json.dumps({"files_checked": len(SOURCES), "valid": not errors, "errors": errors}, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
