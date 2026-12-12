"""Exact source/receipt transition for the previously accepted C005 runtime."""
from .product_migration import canonical,object_bytes,sha,require,REVISION,FILES
from .profile_search import validate_admission
from .profile_migration import MUTABLE
OLD="9f3793c3b1ac5af2fad7b1d2e0042640c85a3c59"
C005_OLD="2033cf64f69c7539de44d2ae2ffe95d45263629e"
C005_NEW="22a2722297d217e359d5c0bf0f396f83f0558fe7"

def transition(before,receipt,revision):
    require(isinstance(revision,str) and REVISION.fullmatch(revision) and revision!=OLD,"candidate_revision")
    require(isinstance(before,dict) and set(before)==set(FILES),"configuration_inventory")
    cfg,lm,rm=(object_bytes(before[k]) for k in MUTABLE)
    require(set(cfg)=={"revision","gateway_uid","model_uid","consent_uid","profile_search"},"baseline_config")
    admission=validate_admission(cfg["profile_search"])
    require(set(admission)=={"profiles","runtime_sha256"} and set(admission["profiles"])=={"private","tor"},"baseline_admission")
    require(cfg["revision"]==lm.get("revision")==rm.get("revision")==OLD,"baseline_revision")
    require(lm.get("config_sha256")==sha(before["local_config"]) and rm.get("candidate")==sha(before["ingress"]),"baseline_manifest")
    accepted=object_bytes(receipt)
    require(accepted.get("revision")==C005_OLD and accepted.get("acceptance_revision")==C005_OLD
            and accepted.get("status")=="local_fetch_ready_external_gates_pending","baseline_c005_receipt")
    new_config=canonical(cfg|{"revision":revision,"profile_search":admission|{"fetch_profiles":list(admission["profiles"])}})
    return (before|{"local_config":new_config,"local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
                   "remote_manifest":canonical(rm|{"revision":revision})},
            canonical(accepted|{"acceptance_revision":C005_NEW}))
