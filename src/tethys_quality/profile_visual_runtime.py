"""C006 root-only scoped visual transport; called under the existing C005 lock."""
import ipaddress
import os
from pathlib import Path
import secrets
from .profile_search import validate_admission,seal_matches

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def network(c,row,profile,admission,unit,common,python):
    require(os.geteuid()==0,"root_required")
    require(profile in ("private","tor"),"invalid_profile")
    admission=validate_admission(admission)
    require(profile in admission.get("visual_profiles",[]),"profile_visual_not_admitted")
    require(seal_matches(c,admission),"profile_runtime_unverified")
    require(isinstance(row,dict),"invalid_request")
    if row.get("operation")=="fetch_public_image":
        require(set(row)=={"operation","url"},"invalid_request")
    else:
        require(row.get("profile")==profile and row.get("consent") is True
                and row.get("provider") in ("trace.moe","yandex_cbir","iqdb"),"provider_not_admitted")
    v,cid,fingerprint=c.c004_state()
    require(c.mem_available()>=700 and not c.guard_exists(),"network_preflight")
    a=c.account_state()[profile]
    require(not c.account_processes(a["uid"]),"profile_uid_busy")
    broker,job=c.unit_names(profile)
    require(not c.unit_active(broker) and not c.unit_active(job) and not c.runtime_dir(profile).exists()
            and not (c.RUN/(profile+".json")).exists(),"stale_profile_job")
    extra=tuple(ipaddress.collapse_addresses((*[ipaddress.IPv4Network(x) for x in v["blocked_public"]],
                     ipaddress.IPv4Interface(v["address"]).network)))
    ns=Path("/run/netns")/c.c4cfg.NS[profile]
    inode=ns.stat().st_ino
    require(inode!=Path("/proc/1/ns/net").stat().st_ino,"visual_namespace_mismatch")
    proxy=[c.c4cfg.TRANSIT["tor"][1],9050] if profile=="tor" else None
    envelope={"request":row,"dns":v["dns"],"extra":[str(n) for n in extra],
              "profile":profile,"tor_proxy":proxy,"namespace_inode":inode}
    user=c.ACCOUNT[profile]
    name="tethys-c006-profile-upload-"+secrets.token_hex(8)+".service"
    props=common()+["User="+user,"Group="+user,"NetworkNamespacePath="+str(ns),
                    "BindsTo="+c.C004_SERVICE,"After="+c.C004_SERVICE,
                    "MemoryMax=128M","TasksMax=16","CPUQuota=100%","RuntimeMaxSec=50","TimeoutStopSec=5"]
    try:
        require(seal_matches(c,admission),"profile_runtime_unverified")
        result=unit(name,props,python,"tethys_evidence.upload",envelope,65)
    finally:
        c.stop_unit(name)
        require(not c.account_processes(a["uid"]) and not c.guard_exists(),"profile_upload_cleanup_failed")
        require(c.base.inspect_core()==cid and c.base.fingerprint()==fingerprint,"standard_core_changed")
    require(ns.stat().st_ino==inode and seal_matches(c,admission),"profile_runtime_unverified")
    return result
