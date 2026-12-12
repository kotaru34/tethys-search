"""Revision-only gateway transition preserving accepted C004 worker admission."""
from .product_migration import FILES,REVISION,canonical,object_bytes,sha,require
from .profile_search import validate_admission,PROFILES

OLD="9a1c4305d6c3dd0d558915fc7b2fbf84c344c246"

def transition(before,revision):
    require(isinstance(revision,str) and REVISION.fullmatch(revision) and revision!=OLD,"candidate_revision")
    require(isinstance(before,dict) and set(before)==set(FILES),"configuration_inventory")
    cfg,lm,rm=(object_bytes(before[k]) for k in ("local_config","local_manifest","remote_manifest"))
    require(set(cfg)=={"revision","gateway_uid","model_uid","consent_uid","profile_search"},"baseline_config")
    a=validate_admission(cfg["profile_search"])
    require(set(a)=={"profiles","fetch_profiles","runtime_sha256"} and set(a["profiles"])==set(a["fetch_profiles"])==set(PROFILES),"baseline_admission")
    require(cfg["revision"]==lm.get("revision")==rm.get("revision")==OLD,"baseline_revision")
    require(lm.get("config_sha256")==sha(before["local_config"]) and rm.get("candidate")==sha(before["ingress"]),"baseline_manifest")
    new_config=canonical(cfg|{"revision":revision})
    return before|{"local_config":new_config,"local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
                   "remote_manifest":canonical(rm|{"revision":revision})}
