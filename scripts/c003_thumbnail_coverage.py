#!/usr/bin/env python3
"""Read one previously captured local JSON/HTML response from stdin.
No live query, DNS, HTTP, raw URL, raw HTML or user query in output.
"""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from tethys_quality.thumbnail_coverage import audit_results,audit_markup,MAX_HTML

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--format",choices=("json","html"),required=True)
    args=parser.parse_args()
    report={"checkpoint":"C003ThumbnailCoverage","new_upstream_requests":0}
    try:
        raw=sys.stdin.buffer.read(MAX_HTML+1)
        if not 1<=len(raw)<=MAX_HTML:
            raise ValueError("input_budget")
        text=raw.decode("utf-8")
        result=audit_results(json.loads(text)) if args.format=="json" else audit_markup(text)
        report.update(status="observed",result=result)
    except (ValueError,TypeError,UnicodeError,RecursionError):
        report.update(status="invalid_input",error="coverage_input")
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="observed" else 1

if __name__=="__main__":
    sys.exit(main())
