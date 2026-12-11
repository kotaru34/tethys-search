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
from tethys_quality.browser_capture import audit_har,MAX_HAR

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--format",choices=("json","html","har"),required=True)
    parser.add_argument("--origin",help="Expected origin for local HAR review, not emitted")
    args=parser.parse_args()
    report={"checkpoint":"C003ThumbnailCoverage","new_upstream_requests":0}
    try:
        limit=MAX_HAR if args.format=="har" else MAX_HTML
        if (args.format=="har")!=bool(args.origin):
            raise ValueError("origin_required_for_har")
        raw=sys.stdin.buffer.read(limit+1)
        if not 1<=len(raw)<=limit:
            raise ValueError("input_budget")
        text=raw.decode("utf-8")
        if args.format=="har":
            result=audit_har(json.loads(text),args.origin)
        else:
            result=audit_results(json.loads(text)) if args.format=="json" else audit_markup(text)
        report.update(status="observed",result=result)
    except (ValueError,TypeError,UnicodeError,RecursionError):
        report.update(status="invalid_input",error="coverage_input")
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="observed" else 1

if __name__=="__main__":
    sys.exit(main())
