import argparse
import json
import sys
from pathlib import Path
import yaml
from .pipeline import PipelineError,ROOT,run_pipeline

def main(argv=None):
    parser=argparse.ArgumentParser(description="Rebuild Olist analysis from seven original CSVs.")
    parser.add_argument("--raw-dir",type=Path,default=ROOT/"data"/"raw")
    parser.add_argument("--output-dir",type=Path,default=ROOT/"build")
    parser.add_argument("--config",type=Path,default=ROOT/"config"/"analysis.example.yaml")
    parser.add_argument("--list-sources", action="store_true",
                        help="print input CSV filenames and required columns as JSON, then exit")
    args=parser.parse_args(argv)
    if args.list_sources:
        from .sources import SOURCES
        print(json.dumps([{"table": table, "filename": filename, "columns": columns.split(",")}
                          for table, (filename, columns) in SOURCES.items()], indent=2))
        return 0
    try:
        config=yaml.safe_load(args.config.read_text(encoding="utf-8"))
        if not isinstance(config,dict): raise PipelineError("Config must be a mapping")
        result=run_pipeline(args.raw_dir,args.output_dir,config)
    except (PipelineError,OSError,yaml.YAMLError) as error:
        print("Analysis failed: "+str(error),file=sys.stderr);return 2
    print(json.dumps({"status":result["status"],"blocking_failures":result["quality"]["blocking_failures"],
                      "warnings":result["quality"]["warnings"],"queries":len(result["analyses"]),
                      "elapsed_seconds":result["runtime"]["elapsed_seconds"]}))
    return 0

