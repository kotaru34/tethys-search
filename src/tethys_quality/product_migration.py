"""Pure C003/C006/C008 configuration transition from the accepted Q20 pins."""
import hashlib
import json
import re
from .policy import installed_video_pool,extended_production_settings,family_visual_settings
from tethys_remote.ingress import extend_config,family_visual_config

OLD_EVIDENCE="79bc5297caf1f2a5d30fef01f11b875c846bd562"
OLD_TRANSPORT="317d8e3afda30cc84d63066b1d4da2f4bd2940d7"
C005="2033cf64f69c7539de44d2ae2ffe95d45263629e"
FILES=("settings","local_config","local_manifest","ingress","remote_manifest")
REVISION=re.compile(r"[a-f0-9]{40}\Z")

def require(ok,code):
    if not ok:
        raise ValueError(code)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(row):
    return (json.dumps(row,ensure_ascii=True,sort_keys=True,separators=(",",":"))+"\n").encode()

def object_bytes(data):
    require(type(data) is bytes and 1<=len(data)<=65536,"configuration_budget")
    row=json.loads(data)
    require(isinstance(row,dict),"configuration_schema")
    return row

def transition(data,revision,c003_baseline,family,bind):
    """No mutation. Validate exact renderer/configuration and manifest pins.
    Preserve identities, unit hashes, credential hashes and original C003 backup.
    Runtime validation of installed files and service ownership is separate.
    """
    require(isinstance(revision,str) and REVISION.fullmatch(revision) and revision not in (OLD_EVIDENCE,OLD_TRANSPORT,C005),"candidate_revision")
    require(isinstance(data,dict) and set(data)==set(FILES),"configuration_inventory")
    old_settings=object_bytes(data["settings"])
    extras=installed_video_pool(old_settings)[1:]
    require(old_settings==extended_production_settings(extras),"baseline_settings_drift")
    local=object_bytes(data["local_config"])
    lm=object_bytes(data["local_manifest"])
    rm=object_bytes(data["remote_manifest"])
    require(local.get("revision")==lm.get("revision")==OLD_EVIDENCE and lm.get("config_sha256")==sha(data["local_config"]),"local_manifest_drift")
    require(type(c003_baseline) is bytes and 1<=len(c003_baseline)<=65536,"ingress_budget")
    old_ingress=extend_config(c003_baseline.decode("utf-8"),c003_baseline.decode("utf-8"),bind).encode()
    require(data["ingress"]==old_ingress and rm.get("revision")==OLD_TRANSPORT and rm.get("baseline")==sha(c003_baseline)
            and rm.get("candidate")==sha(old_ingress),"remote_manifest_drift")
    new_ingress=family_visual_config(old_ingress.decode(),old_ingress.decode(),family).encode()
    new_config=canonical(local|{"revision":revision})
    return {"settings":canonical(family_visual_settings(extras)),
            "local_config":new_config,"local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
            "ingress":new_ingress,"remote_manifest":canonical(rm|{"revision":revision,"candidate":sha(new_ingress)})}

def validate_known_state(current,before,after):
    """Rollback accepts only known before/after bytes, even after a partial apply."""
    require(isinstance(current,dict) and set(current)==set(before)==set(after)==set(FILES),"configuration_inventory")
    for name in FILES:
        require(current[name] in (before[name],after[name]),"configuration_drift_"+name)

def invariant_changes(before,after,settings_sha,ingress_sha):
    """Container identity, listener inventory and unrelated hashes must survive."""
    require(isinstance(before,dict) and isinstance(after,dict),"invariant_schema")
    require(set(before)==set(after) and {"settings","ingress","secret","tcp","core","firewall"}<=set(before),"invariant_schema")
    expected=before|{"settings":settings_sha,"ingress":ingress_sha}
    return sorted(k for k in expected if expected[k]!=after[k])
