#!/usr/bin/env python3
"""Check whether a retained broker fault can be recovered automatically.

Local-only check, no upstream query, no network/guard mutation. The backend
itself owns the marker and clears it only when this process succeeds.
"""
import os
from pathlib import Path
import sys

BASE=Path("/opt/tethys-search")
def main():
    if os.geteuid()!=0:return 1
    sys.path.insert(0,str(BASE/"scripts"))
    import c005 as c
    try:
        # Owner, namespaces, core, routes and worker state must be valid.
        # The lock also excludes any direct C005 operation by the owner.
        with c.lock():
            c.installed()
            c.c004_state()
            if c.guard_exists():
                return 1
            for role,account in c.account_state().items():
                if c.account_processes(account["uid"]) or (c.RUN/(role+".json")).exists():
                    return 1
        return 0
    except Exception:
        return 1
if __name__=="__main__":
    sys.exit(main())
