"""Revision-only update of the accepted profile gateway, preserving its seal."""
from .product_migration import canonical,object_bytes,sha,require,REVISION,FILES
from .profile_search import validate_admission
from .profile_migration import MUTABLE
OLD="1239113d1042d6a98189c2af3e079bf1203aa882"

def transition(before,revision):
    require(isinstance(revision,str) and REVISION.fullmatch(revision) and revision!=OLD,"candidate_revision")
    require(isinstance(before,dict) and set(before)==set(FILES),"configuration_inventory")
    cfg,lm,rm=(object_bytes(before[k]) for k in MUTABLE)
    require(set(cfg)=={"revision","gateway_uid","model_uid","consent_uid","profile_search"},"baseline_config")
    validate_admission(cfg["profile_search"])
    require(cfg["revision"]==lm.get("revision")==rm.get("revision")==OLD,"baseline_revision")
    require(lm.get("config_sha256")==sha(before["local_config"]) and rm.get("candidate")==sha(before["ingress"]),"baseline_manifest")
    new_config=canonical(cfg|{"revision":revision})
    return before|{"local_config":new_config,"local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
                   "remote_manifest":canonical(rm|{"revision":revision})}
