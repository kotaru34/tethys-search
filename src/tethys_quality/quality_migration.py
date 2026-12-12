"""Pure revision-only transition from the accepted product. No runtime I/O."""
from .product_migration import canonical,object_bytes,sha,require,REVISION

OLD="95de01254adf65e8285c2ae6495fe3278d3c7dc3"
FILES=("settings","local_config","local_manifest","ingress","remote_manifest")
MUTABLE=("local_config","local_manifest","remote_manifest")
# Exact permitted runtime paths. Do not silently include thumbnail, transport,
# core settings, C005, provider policy or a native client update.
RUNTIME=frozenset(("deploy/family-visual/app.js","src/tethys_evidence/gateway_dispatch.py",
                   "src/tethys_evidence/lens.py","src/tethys_evidence/visual_normalize.py",
                   "src/tethys_quality/quick.py","src/tethys_quality/quick_trial.py",
                   "src/tethys_quality/quality_migration.py"))
OPERATOR=frozenset(("scripts/c006_c007_q_quality_trial.py","scripts/c006_c007_q_quality_migrate.py"))

def scope(paths):
    require(isinstance(paths,(list,tuple)) and bool(paths),"empty_release_scope")
    require(all(p in RUNTIME|OPERATOR or p in ("README.md","CHECKPOINT.md")
                or p.startswith(("docs/","tests/",".github/workflows/")) for p in paths),"quality_scope_changed")
    require("src/tethys_quality/quick.py" in paths and "src/tethys_evidence/visual_normalize.py" in paths,"quality_scope_missing")

def transition(before,revision):
    require(isinstance(revision,str) and REVISION.fullmatch(revision) and revision!=OLD,"candidate_revision")
    require(isinstance(before,dict) and set(before)==set(FILES),"configuration_inventory")
    local,lm,rm=(object_bytes(before[k]) for k in MUTABLE)
    require(local.get("revision")==lm.get("revision")==rm.get("revision")==OLD,"baseline_revision")
    require(lm.get("config_sha256")==sha(before["local_config"]) and rm.get("candidate")==sha(before["ingress"]),"baseline_manifest")
    new_config=canonical(local|{"revision":revision})
    return before|{"local_config":new_config,"local_manifest":canonical(lm|{"revision":revision,"config_sha256":sha(new_config)}),
                   "remote_manifest":canonical(rm|{"revision":revision})}

def validate_known(current,before,after):
    require(set(current)==set(before)==set(after)==set(FILES),"configuration_inventory")
    for k in FILES:
        require(current[k] in (before[k],after[k]),"configuration_drift_"+k)
