"""Pure transition and recovery validation for an explicitly reviewed C004 restart."""
import json
import re
from .product_migration import FILES,REVISION,canonical,object_bytes,sha,require
from .profile_search import validate_admission,PROFILES
from .profile_engines import expanded_settings

OLD="db0ed9fb082ae6062ceff54c9e0e69f02164a40e"

def worker_candidates(before):
    require(isinstance(before,dict) and set(before)==set(PROFILES),"worker_inventory")
    return {role:expanded_settings(before[role].decode("utf-8"),role).encode("utf-8") for role in PROFILES}

def rebind(before,revision,seal):
    require(isinstance(revision,str) and REVISION.fullmatch(revision),"candidate_revision")
    require(isinstance(seal,str) and re.fullmatch(r"[a-f0-9]{64}",seal),"runtime_seal")
    require(isinstance(before,dict) and set(before)==set(FILES),"configuration_inventory")
    cfg,lm,rm=(object_bytes(before[k]) for k in ("local_config","local_manifest","remote_manifest"))
    require(set(cfg)=={"revision","gateway_uid","model_uid","consent_uid","profile_search"},"baseline_config")
    a=validate_admission(cfg["profile_search"])
    require(set(a)=={"profiles","fetch_profiles","runtime_sha256"} and set(a["profiles"])==set(a["fetch_profiles"])==set(PROFILES),"baseline_admission")
    require(cfg["revision"]==lm.get("revision")==rm.get("revision")==OLD,"baseline_revision")
    require(lm.get("config_sha256")==sha(before["local_config"]) and rm.get("candidate")==sha(before["ingress"]),"baseline_manifest")
    new_config=canonical(cfg|{"revision":revision,"profile_search":a|{"runtime_sha256":seal}})
    # Rollback intentionally needs a new seal too: the old workers no longer exist.
    return before|{"local_config":new_config,"local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
                   "remote_manifest":canonical(rm|{"revision":revision})}

def validate_known(current,*states):
    require(bool(states) and all(set(x)==set(current) for x in states),"configuration_inventory")
    require(all(any(value==state[key] for state in states) for key,value in current.items()),"configuration_drift")

def network_fingerprint(config,nft_digest,addresses,routes):
    """Preserve network semantics, ignoring only ephemeral kernel identities/lifetimes."""
    require(set(addresses)==set(routes)=={"uplink","private","tor"},"network_inventory")
    def sorted_rows(rows):
        return sorted(rows,key=lambda x:canonical(x))
    address_view={}
    route_view={}
    for role,links in addresses.items():
        address_view[role]=sorted_rows([{"ifname":link["ifname"],
            "mtu":link["mtu"],
            "addr_info":sorted_rows([{k:v for k,v in a.items() if k not in ("valid_life_time","preferred_life_time")} for a in link.get("addr_info",[])])} for link in links])
    for role,entries in routes.items():
        route_view[role]=sorted_rows([{k:v for k,v in row.items() if k!="expires"} for row in entries])
    return sha(canonical({"config":config,"nft":nft_digest,"addresses":address_view,"routes":route_view}))
