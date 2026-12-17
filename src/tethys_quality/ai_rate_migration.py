"""Exact AI-only ingress and gateway revision transition."""
from .product_migration import FILES,REVISION,canonical,object_bytes,sha,require
from tethys_remote.ingress import remove_ai_rate_limits

OLD="5320c38dd47a165ac7983edc4df896b115580883"

def transition(before,revision):
    require(isinstance(revision,str) and REVISION.fullmatch(revision) and revision!=OLD,"candidate_revision")
    require(isinstance(before,dict) and set(before)==set(FILES),"configuration_inventory")
    cfg,lm,rm=(object_bytes(before[k]) for k in ("local_config","local_manifest","remote_manifest"))
    require(cfg.get("revision")==lm.get("revision")==rm.get("revision")==OLD,"baseline_revision")
    require(lm.get("config_sha256")==sha(before["local_config"]) and rm.get("candidate")==sha(before["ingress"]),"baseline_manifest")
    ingress=remove_ai_rate_limits(before["ingress"].decode("utf-8")).encode("utf-8")
    new_config=canonical(cfg|{"revision":revision})
    return before|{"ingress":ingress,"local_config":new_config,
        "local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
        "remote_manifest":canonical(rm|{"revision":revision,"candidate":sha(ingress)})}
