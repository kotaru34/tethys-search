#!/usr/bin/env python3
"""S0 recorded through the executing path: one engine per observation, results written to the
ledger. The three facts the ledger keeps apart are taken from what the listener answered, not
from what was assumed: the outcome, which path produced it, and whether a challenge was solved
or merely reached.

A row is a result. An outcome that produced rows is recorded as ok whatever status the parser
carried, so the two are not merged. A single observation names no cause.

Counts, statuses, engine names and timings only. No provider text, no query bodies, no cookies.
"""
import json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tethys_quality import ledger

BASE = os.environ.get("TETHYS_DEV_BASE", "http://127.0.0.1:32800")
STATE = os.environ.get("TETHYS_LEDGER", "/tmp/ledger-exec-standard.json")
PEER = os.environ.get("TETHYS_OBS", "3")
FIXTURE = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
CASES = (("pve", "Proxmox VE ZFS storage documentation"),)
ENGINES = ("google_serp", "bing_visual", "google_lens")
TARGET = {"google_serp": "/search", "bing_visual": "/reverse-image", "google_lens": "/reverse-image"}
PAUSE_SECONDS = 1.0

def ask(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=200) as handle:
            return json.loads(handle.read())
    except Exception as exc:
        return {"status": "network_error", "error": str(exc)[:40], "rows": 0}

def main():
    state = {}
    for _case, query in CASES:
        for engine in ENGINES:
            for i in range(int(PEER)):
                params = {"q": query} if engine == "google_serp" else {"url": FIXTURE, "provider": engine}
                answer = ask(TARGET[engine], params)
                rows = int(answer.get("rows") or 0)
                outcome = "ok" if rows else ledger.reason(answer.get("status") or "unknown")
                # A challenge is recorded as reached, not as solved, unless an answer followed
                # in the same observation. Rows are the only evidence of a pass.
                challenge = "solved" if rows and answer.get("status") == "challenge" else (
                    "unsolved" if outcome == "challenge" else "not_challenged")
                scope = "search" if engine == "google_serp" else "reverse_image"
                row = ledger.record(state, profile="standard", scope=scope, target_name=engine,
                                   path="browser", outcome=outcome,
                                   elapsed_ms=int(answer.get("ms") or 0), challenge=challenge)
                print({"observation": i + 1, "engine": engine, "outcome": outcome,
                       "reported_status": answer.get("status"), "rows": rows,
                       "error": answer.get("error")}, flush=True)
                if PAUSE_SECONDS:
                    time.sleep(PAUSE_SECONDS)
    path = ledger.write(state, STATE)
    for row in ledger.summary(state):
        print(row["target"], row["observations"], row["by_outcome"], row["by_challenge"],
              row["mean_ms"], "ms")
    print("written:", path)
    return 0

if __name__ == "__main__":
    sys.exit(main())
