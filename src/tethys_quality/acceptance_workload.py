"""Pure checks for a fixed, bounded C009 workload and staged recovery."""
from collections.abc import Mapping
from pathlib import Path
import tempfile
from .final_acceptance import probe_passed, MIN_RUN_MIB
from .quality_migration import FILES, MUTABLE, transition, validate_known
from .product_migration import sha

WAVES=3
INTERVAL_SECONDS=20
USER_LIMIT=6
WINDOW_SECONDS=60

def budget(row, remaining):
    b=row.get("budget") if isinstance(row,Mapping) else None
    return (isinstance(b,Mapping) and type(b.get("remaining")) is int
            and b["remaining"]==remaining and b.get("user_limit")==USER_LIMIT
            and b.get("window_seconds")==WINDOW_SECONDS
            and type(b.get("retry_after_seconds")) is int
            and 0<=b["retry_after_seconds"]<=WINDOW_SECONDS)

def cache_observation(original, repeated, remaining):
    return (original.get("status")=="ok" and original.get("cache_hit") is False
            and repeated.get("status")=="ok" and repeated.get("cache_hit") is True
            and bool(original.get("results")) and original["results"]==repeated.get("results")
            and original.get("retrieved_at")==repeated.get("retrieved_at")
            and budget(original,remaining) and budget(repeated,remaining))

def rate_observation(row):
    return (row.get("status")=="rate_limited" and row.get("error")=="request_budget"
            and row.get("cache_hit") is False and budget(row,0)
            and row["budget"]["retry_after_seconds"]>0)

def resource_safe(now, first):
    return (now["available_ram_mib"]>=MIN_RUN_MIB
            and now["available_disk_mib"]>=MIN_RUN_MIB
            and now["oom_kill"]==first["oom_kill"])

def workload_complete(rows):
    if len(rows)!=WAVES:
        return False
    return all(r.get("overlap") is True and probe_passed(r.get("backend",{}))
               and probe_passed(r.get("gateway",{})) and r.get("gateway_budget") is True
               and r.get("pdf_ok") is True and r.get("pdf_budget") is True
               for r in rows)

def restore_rehearsal(parent, before, after, revision, atomic):
    """Use actual saved bytes only in private temporary staging; never target
    a production path. Exercise a simulated interrupted revision transition
    and rollback with the existing atomic writer. Not a VM backup restore."""
    if set(before)!=set(FILES) or after!=transition(before,revision):
        raise ValueError("recovery_input")
    with tempfile.TemporaryDirectory(prefix="c009-rehearsal-",dir=parent) as tmp:
        root=Path(tmp)
        def read():
            return {k:(root/k).read_bytes() for k in FILES}
        def put(k,data):
            atomic(root/k,data,mode=0o600)
        for k in FILES:
            put(k,after[k])
        checks={"staged_after":read()==after}
        # Simulate known partial rollback, not corruption of installed state.
        put(MUTABLE[0],before[MUTABLE[0]])
        current=read()
        validate_known(current,before,after)
        checks["mixed_state_recognized"]=current!=before and current!=after
        for k in MUTABLE:
            put(k,before[k])
        checks["rollback_bytes"]=read()==before
        checks["unchanged_nonmutable"]=all(read()[k]==after[k] for k in FILES if k not in MUTABLE)
        # Reconstruct new state solely from staged restored bytes.
        reconstructed=transition(read(),revision)
        checks["forward_reconstruction"]=reconstructed==after
        for k in MUTABLE:
            put(k,reconstructed[k])
        checks["forward_bytes"]=read()==after
        checks["private_files"]=all((root/k).stat().st_mode&0o777==0o600 for k in FILES)
    checks["staging_removed"]=not root.exists()
    return checks
