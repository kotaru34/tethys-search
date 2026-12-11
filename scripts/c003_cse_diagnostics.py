#!/usr/bin/env python3
"""Read existing local SearXNG metrics. No upstream search or mutation."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"src"),str(ROOT/"tests")]
from smoke_searxng import request
from tethys_quality.provider_health import cse_metrics,cse_assessment,cse_settings_context,PINNED_DEFAULT_SUSPEND_SECONDS,CSE_ENGINES

SETTINGS=Path("/etc/tethys-search/standard/core-config/settings.yml")

def settings_context():
    # Current accepted Q20 settings are JSON (valid YAML). Do not dump the
    # file, or pretend an unreadable or unfamiliar config proves defaults.
    try:
        with SETTINGS.open("rb") as stream:
            raw=stream.read(65537)
        if len(raw)>65536:
            return cse_settings_context(None)
        return cse_settings_context(json.loads(raw))
    except (OSError,ValueError,TypeError,RecursionError):
        return cse_settings_context(None)

def collect():
    report={"checkpoint":"C003-cse-diagnostics","new_upstream_searches":0,
            "pinned_default_suspend_seconds":PINNED_DEFAULT_SUSPEND_SECONDS,
            "scope":"retained_local_metrics_not_current_cooldown_or_hidden_provider_quota",
            "settings":settings_context(),"checks":{}}
    try:
        code,mime,raw=request("/stats/errors",timeout=8)
        if code!=200 or mime!="application/json":
            raise ValueError("metrics_response")
        report["engines"]=cse_metrics(json.loads(raw))
        report["assessment"]=cse_assessment(report["engines"])
        report["checks"]["metrics_endpoint"]=True
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        report["checks"]["metrics_endpoint"]=False
    try:
        code,mime,raw=request("/config",timeout=8)
        if code!=200 or mime!="application/json":
            raise ValueError("config_response")
        config=json.loads(raw)
        if not isinstance(config,dict) or not isinstance(config.get("engines"),list):
            raise ValueError("config_schema")
        report["inventory"]=[{"name":r["name"],"enabled":r.get("enabled") is True}
            for r in config["engines"] if isinstance(r,dict) and r.get("name") in CSE_ENGINES]
        report["checks"]["config_endpoint"]=True
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        report["checks"]["config_endpoint"]=False
    checks=report["checks"]
    if report["settings"]["metrics_enabled"] is False:
        report["metrics_interpretation"]="configured_disabled_retained_context_not_current"
    elif checks["metrics_endpoint"] and any(x["retained_contexts"] for x in report["engines"].values()):
        report["metrics_interpretation"]="retained_context_present"
    elif checks["metrics_endpoint"]:
        report["metrics_interpretation"]="no_retained_context_inconclusive"
    else:
        report["metrics_interpretation"]="endpoint_unavailable"
    report["status"]="local_diagnostics_ready" if all(checks.values()) else "partial" if any(checks.values()) else "unavailable"
    return report

def main():
    report=collect()
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="local_diagnostics_ready" else 1

if __name__=="__main__":
    sys.exit(main())
