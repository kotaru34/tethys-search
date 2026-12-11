#!/usr/bin/env python3
"""Read existing local SearXNG metrics. No upstream search, sudo or mutation."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"src"),str(ROOT/"tests")]
from smoke_searxng import request
from tethys_quality.provider_health import cse_metrics,cse_assessment,PINNED_DEFAULT_SUSPEND_SECONDS,CSE_ENGINES

def main():
    report={"checkpoint":"C003-cse-diagnostics","new_upstream_searches":0,
            "pinned_default_suspend_seconds":PINNED_DEFAULT_SUSPEND_SECONDS,
            "scope":"retained_local_metrics_not_current_cooldown_or_hidden_provider_quota"}
    try:
        code,mime,raw=request("/stats/errors",timeout=8)
        if code!=200 or mime!="application/json":
            raise ValueError("metrics_response")
        report["engines"]=cse_metrics(json.loads(raw))
        report["assessment"]=cse_assessment(report["engines"])
        code,mime,raw=request("/config",timeout=8)
        if code!=200 or mime!="application/json":
            raise ValueError("config_response")
        config=json.loads(raw)
        if not isinstance(config,dict) or not isinstance(config.get("engines"),list):
            raise ValueError("config_schema")
        report["inventory"]=[{"name":r["name"],"enabled":r.get("enabled") is True}
            for r in config["engines"] if isinstance(r,dict) and r.get("name") in CSE_ENGINES]
        report["status"]="local_diagnostics_ready"
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        report["status"]="unavailable"
        report["error"]="local_metrics_or_config_unavailable"
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="local_diagnostics_ready" else 1

if __name__=="__main__":
    sys.exit(main())
