#!/usr/bin/env python3
"""Live probe for the S6 connection pool and the S3 claim rule. Run it on the host that can
reach the instance. Nothing is written outside the dev checkout: no production file, no service,
no settings change. Output is counts and timings only, never provider text.

Two parts, kept separate because they prove different things:
  network   - real connections through the pool: cold, reused, and origin isolation.
  simulated - the claim rule against a run that was killed while it held the slot. This is the
              rule being exercised, not a real interruption observed on the host.
"""
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from tethys_search import fetch_policy as policy
from tethys_search.fetch_transport import Budget, Transport
from tethys_quality import ledger
from tethys_quality.pool_cache import pool_for

DNS = os.environ.get("TETHYS_DNS", "9.9.9.9")
BASE = os.environ.get("TETHYS_SEARCH_BASE", "http://127.0.0.1:8080")
ORIGIN = os.environ.get("TETHYS_PROBE_ORIGIN", "pve.proxmox.com")
PATHS = ("/", "/webhelp/index.html", "/webhelp/topics/storage/zfs.html")
LIMIT = 120000


def network(profile):
    pool = pool_for(profile)
    if pool is None:
        print("pooling:", profile, "is not in scope, so nothing is pooled for it")
        return
    t = Transport(profile, DNS, budget=Budget(60), pool=pool)
    print(f"--- network, profile {profile}, origin {ORIGIN} ---")
    for i, path in enumerate(PATHS):
        start = time.monotonic()
        try:
            reply = t.get(f"https://{ORIGIN}{path}", limit=LIMIT)
            ms = int((time.monotonic() - start) * 1000)
            print(f"{i} status {reply.status} {len(reply.body)} bytes in {ms} ms "
                  f"| reused {pool.reused} opened {pool.opened}")
        except Exception as error:
            ms = int((time.monotonic() - start) * 1000)
            print(f"{i} error {error} after {ms} ms | reused {pool.reused} opened {pool.opened}")
    # An unframed response has no knowable boundary: it is read to EOF and never pooled.
    unframed = pool.give(profile, (ORIGIN, 443), None)
    print(f"unframed response pooled? {unframed} (never)")
    print(f"isolation: a different origin gets nothing from this pool: "
          f"{pool.take(profile, ('other.example.org', 443)) is None}")
    pool.close()
    print(f"totals: opened {pool.opened}, reused {pool.reused}, held {len(pool.connections)}")


def instance(profile="standard", engines=("bing", "google cse", "yahoo", "mwmbl")):
    print(f"--- instance through the existing driver, {BASE}, one engine per request ---")
    import s0_ledger_run as driver
    try:
        probe = driver.make_request(BASE)
        code, _, body = probe("/statistics", {"format": "json"}, timeout=15)
        print(f"reachable: HTTP {code}")
        if code != 200:
            return
    except Exception as error:
        print(f"not reachable from here: {error}. Run this part on the instance host.")
        return
    state = {}
    for engine in engines:
        report = driver.run(BASE, engines=(engine,), cases=[("pve", "Proxmox VE ZFS storage documentation",
                                                        "standard", "en", ("pve.proxmox.com",), ("zfs", "storage"))],
                            state=state, quiet=True, pause=0)
        row = state[("standard", "search", engine)]
        print(f"{engine}: {row['by_outcome']} mean {row['mean_ms']} ms, path {row['by_path']}")


def claim_rule(profile="standard"):
    print("--- claim rule, real child process killed while it holds the claim ---")
    root = tempfile.mkdtemp(prefix="tethys-probe-")
    from tethys_search.fetch_session import STALE_CLAIM_SECONDS, acquire_lock, release_lock, session_dir
    src = str(ROOT / "src")
    child = subprocess.Popen([sys.executable, "-c",
        "import sys,time;sys.path.insert(0,%r);"
        "from tethys_search.fetch_session import acquire_lock;"
        "print(acquire_lock(%r,%r,'child',lambda:1000.0));time.sleep(30)" % (src, root, profile)],
        stdout=subprocess.PIPE)
    print("child claimed the slot:", child.stdout.readline().decode().strip())
    child.kill()
    child.wait()
    print("right after the kill, another run accepted? ", acquire_lock(root, profile, "next", lambda: 1000.0),
          "-> must be False; the claim is younger than the ceiling, so nothing is guessed at")
    # The dead run can still release a claim it holds. It cannot release one another owner
    # took over, which is what the next two lines show.
    print("dead run releases its own claim:", release_lock(root, profile, "child"))
    lock = session_dir(root, profile) / "session.lock"
    lock.write_text("other\n1000.0", encoding="utf-8")
    print("a claim another run took over is not released by the old owner:",
          not release_lock(root, profile, "child"))
    # A claim can only be read as stale from the age it recorded. A real interrupted run is
    # stale only after 3660 s have passed, so this writes a claim at that age and re-reads it.
    lock = session_dir(root, profile) / "session.lock"
    lock.write_text(f"dead\n{1000.0 - STALE_CLAIM_SECONDS - 1}", encoding="utf-8")
    print("past the derived ceiling the claim is cleared and the slot taken:",
          acquire_lock(root, profile, "next", lambda: 1000.0))
    print("inside the ceiling a claim still blocks:",
          not acquire_lock(root, profile, "third", lambda: 1000.0))
    # An age that cannot be read blocks, it is never guessed at.
    lock = session_dir(root, "private") / "session.lock"
    lock.write_text("noage", encoding="utf-8")
    print("claim with no recorded age blocks:", not acquire_lock(root, "private", "next", lambda: 1000.0))
    print("inspection path:", lock)


if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else "all"
    profile = sys.argv[2] if len(sys.argv) > 2 else "standard"
    if part in ("all", "network"):
        network(profile)
    if part in ("all", "instance"):
        instance(profile)
    if part in ("all", "claim"):
        claim_rule(profile)
