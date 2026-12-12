"""Exact configuration transition from the accepted quality revision."""
from .product_migration import canonical,object_bytes,sha,require,REVISION,FILES
from .profile_search import validate_admission
OLD="ef8e35ea61a2196ac3c2289f00c3f3061cfcc409"
MUTABLE=("local_config","local_manifest","remote_manifest")
def transition(before,revision,admission):
    require(isinstance(revision,str) and REVISION.fullmatch(revision) and revision!=OLD,"candidate_revision")
    require(isinstance(before,dict) and set(before)==set(FILES),"configuration_inventory")
    validate_admission(admission)
    cfg,lm,rm=(object_bytes(before[k]) for k in MUTABLE)
    require(set(cfg)=={"revision","gateway_uid","model_uid","consent_uid"},"baseline_config")
    require(cfg["revision"]==lm.get("revision")==rm.get("revision")==OLD,"baseline_revision")
    require(lm.get("config_sha256")==sha(before["local_config"]) and rm.get("candidate")==sha(before["ingress"]),"baseline_manifest")
    new_config=canonical(cfg|{"revision":revision,"profile_search":admission})
    return before|{"local_config":new_config,"local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
                   "remote_manifest":canonical(rm|{"revision":revision})}
