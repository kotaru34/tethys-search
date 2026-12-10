#!/usr/bin/env python3
"""Optional local HAR inspection. Never upload the original HAR."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tethys_quality.browser_audit import har_audit

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--har",required=True,type=Path)
    p.add_argument("--origin",required=True)
    a=p.parse_args()
    try:
        with a.har.open("rb") as f:
            report=har_audit(f.read(32*1024*1024+1),a.origin)
        report["status"]="completed"
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        report={"status":"failed","error":"har_input"}
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"]=="completed" else 1

if __name__=="__main__":
    sys.exit(main())
