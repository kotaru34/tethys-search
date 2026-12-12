#!/usr/bin/env python3
"""Real pinned image startup in CI. No public ports or live provider probes."""
import json
import os
from pathlib import Path
import secrets
import subprocess as sp
import sys
import tempfile
import time

from c006_c007_q_batch import Trial,out,call,require
from tethys_quality.policy import trial_settings,production_settings,POOLS,ALL_ENGINES
ROOT=Path(__file__).resolve().parents[1]

def boot(image,settings,expected,production=False,extended=False,selected=False,family_visual=False,replacement=None):
    with tempfile.TemporaryDirectory(prefix="q-boot-") as tmp:
        path=Path(tmp)
        path.chmod(0o755)
        conf=path/"config"
        conf.mkdir(mode=0o755)
        f=conf/"settings.yml"
        f.write_text(json.dumps(settings))
        f.chmod(0o600)
        t=Trial(None,path)
        t.created=True
        try:
            started=call("docker","run","-d","--pull","never","--name",t.name,
                "--label","org.tethys.quality-trial="+t.tag,"--network","none",
                "--memory","1024m","--memory-swap","1024m","--cpus","1.5","--pids-limit","192",
                "--log-driver","local","--log-opt","max-size=1m","--log-opt","max-file=2",
                "--env","SEARXNG_BIND_ADDRESS="+("0.0.0.0" if production else "127.0.0.1"),
                "--env","SEARXNG_PORT=8080","--env","SEARXNG_SECRET="+secrets.token_hex(32),
                "--mount","type=bind,src="+str(conf)+",dst=/etc/searxng",image,timeout=60,check=False)
            if started.returncode:
                # CI-only synthetic paths and ephemeral configuration; this
                # is never used on the operator guest. Surface runtime error.
                print("CI Docker startup error:",started.stderr.decode("utf-8","replace")[-4096:],flush=True)
                try:
                    print("CI Docker state error:",t.inspect()["State"]["Error"][:4096],flush=True)
                except Exception:
                    pass
                raise RuntimeError("ci_docker_start_failed")
            t.id=started.stdout.decode().strip()
            t.python=out("docker","exec",t.name,"/bin/sh","-c","command -v python3 || command -v python")
            def ready(has_footer):
                for _ in range(45):
                    require(t.inspect()["State"]["Running"],"boot_container_exited")
                    try:
                        code,mime,body=t.request("/",timeout=3)
                        if code==200 and mime=="text/html" and expected.encode() in body:
                            require((b'href="/reverse-image"' in body)==has_footer,"boot_family_visual_footer")
                            code,mime,raw=t.request("/config",timeout=3)
                            require(code==200 and mime=="application/json","boot_config")
                            config=json.loads(raw)
                            rows={e["name"]:e for e in config["engines"]}
                            require(set(ALL_ENGINES)<=set(rows),"boot_missing_engine")
                            require(all(rows[e]["enabled"] for pool in POOLS.values() for e in pool),"boot_disabled_default")
                            require(rows["qwant videos"]["enabled"]==(production and not selected),"boot_qwant_enabled")
                            if selected:
                                from tethys_quality.policy import EXTENDED_POOLS,extended_memberships
                                require(extended_memberships(config)=={k:sorted(v) for k,v in EXTENDED_POOLS.items()},"boot_selected_categories")
                            if extended:
                                from tethys_quality.extended import memberships
                                require(memberships(config)["parity"],"boot_extended_categories")
                            return {name:{"enabled":r["enabled"],"categories":sorted(r["categories"])} for name,r in rows.items()}
                    except (OSError,ValueError):
                        pass
                    time.sleep(2)
                raise RuntimeError("boot_not_ready")
            initial=ready(family_visual)
            print(json.dumps({"scope":"extended" if extended else "production" if production else "trial","status":"ready","engines":len(initial)}),flush=True)
            if replacement is not None:
                # The exact existing production mechanism atomically replaces
                # a file in a directory bind mount, then restarts the same core.
                from c006_c007_q_promote import atomic,canonical,read_regular
                original=read_regular(f)
                prior=t.inspect()
                require(prior["Id"]==t.id and prior["HostConfig"]["NetworkMode"]=="none","product_boot_identity")
                def switch(data,footer):
                    atomic(f,data)
                    call("docker","restart","-t","10",t.name,timeout=60)
                    after=t.inspect()
                    # Docker returns mounts as an unordered inventory.
                    # Compare all fields, but not their incidental order.
                    def mounts(row):
                        values=row["Mounts"]
                        require(len({x["Destination"] for x in values})==len(values),"product_boot_mount_duplicate")
                        return sorted(values,key=lambda x:x["Destination"])
                    checks={"container_id":after["Id"]==prior["Id"],
                            "image":after["Image"]==prior["Image"],
                            "mounts":mounts(after)==mounts(prior),
                            "environment":after["Config"]["Env"]==prior["Config"]["Env"],
                            "network":after["HostConfig"]["NetworkMode"]==prior["HostConfig"]["NetworkMode"]=="none"}
                    if not all(checks.values()):
                        print(json.dumps({"product_boot_runtime_checks":checks},sort_keys=True),flush=True)
                    require(all(checks.values()),"product_boot_runtime_drift")
                    require(ready(footer)==initial,"product_boot_engine_drift")
                    require(read_regular(f)==data,"product_boot_settings_drift")
                switch(canonical(replacement),True)
                switch(original,False)
                print(json.dumps({"scope":"same pinned isolated SearXNG container","status":"passed",
                                  "atomic_settings_apply":True,"footer_visible":True,"engine_membership_unchanged":True,
                                  "rollback":True,"same_container":True,"no_network":True}),flush=True)
        except Exception:
            print(json.dumps(t.diagnostics()),flush=True)
            raise
        finally:
            require(t.stop(),"boot_cleanup")

def boot_profile(image,profile):
    """Boot the exact C004-derived settings in an isolated CI container."""
    import c003_config,c004_config
    from tethys_quality.profile_engines import expanded_settings,configured_engines,EXTRA_ENGINES
    baseline=c003_config.settings_candidate((ROOT/"deploy/searxng/settings.wikidata.yml.example").read_text())
    settings=expanded_settings(c004_config.settings(baseline,profile),profile)
    with tempfile.TemporaryDirectory(prefix="c004-profile-boot-") as tmp:
        path=Path(tmp); path.chmod(0o755)
        conf=path/"config"; conf.mkdir(mode=0o755)
        f=conf/"settings.yml"; f.write_text(settings); f.chmod(0o600)
        t=Trial(None,path)
        t.created=True
        try:
            t.id=out("docker","run","-d","--pull","never","--name",t.name,
                "--label","org.tethys.quality-trial="+t.tag,"--network","none",
                "--memory","1024m","--memory-swap","1024m","--cpus","1.5","--pids-limit","192",
                "--log-driver","local","--log-opt","max-size=1m","--log-opt","max-file=2",
                "--env","SEARXNG_BIND_ADDRESS=127.0.0.1","--env","SEARXNG_PORT=8080",
                "--env","SEARXNG_SECRET="+secrets.token_hex(32),
                "--mount","type=bind,src="+str(conf)+",dst=/etc/searxng",image,timeout=60)
            t.python=out("docker","exec",t.name,"/bin/sh","-c","command -v python3 || command -v python")
            for _ in range(45):
                require(t.inspect()["State"]["Running"],"profile_boot_container_exited")
                try:
                    code,mime,raw=t.request("/config",timeout=3)
                except (OSError,ValueError,RuntimeError,sp.TimeoutExpired):
                    time.sleep(2); continue
                if code==200 and mime=="application/json":
                    config=json.loads(raw)
                    rows={e["name"]:e for e in config["engines"]}
                    require(set(configured_engines(settings))==set(rows),"profile_boot_engine_inventory")
                    require(all(rows[e]["enabled"] for e in EXTRA_ENGINES),"profile_boot_disabled_candidate")
                    require(("ahmia" in rows)==(profile=="tor"),"profile_boot_onion_scope")
                    require(t.inspect()["HostConfig"]["NetworkMode"]=="none","profile_boot_network")
                    print(json.dumps({"scope":"profile_engine_boot","profile":profile,"status":"ready",
                                      "engines":len(rows),"expanded_enabled":len(EXTRA_ENGINES),"no_network":True}),flush=True)
                    return
                time.sleep(2)
            raise RuntimeError("profile_boot_not_ready")
        except Exception:
            print(json.dumps(t.diagnostics()),flush=True)
            raise
        finally:
            require(t.stop(),"profile_boot_cleanup")

def main():
    refs=[x.strip().split(": ",1)[1] for x in (ROOT/"deploy/searxng/compose.yml").read_text().splitlines() if x.strip().startswith("image: ")]
    require(len(refs)==1 and "@sha256:" in refs[0],"pinned_image")
    image=refs[0]
    call("docker","pull",image,timeout=180)
    boot(image,trial_settings(secrets.token_hex(32)),"Tethys Search Quality Trial")
    boot(image,production_settings(["qwant videos"]),"Tethys Search",production=True)
    from tethys_quality.extended import settings as extended_settings
    boot(image,extended_settings(secrets.token_hex(32)),"Tethys Search Quality Trial",extended=True)
    from tethys_quality.policy import extended_production_settings
    from tethys_quality.policy import family_visual_settings
    boot(image,extended_production_settings(["sepiasearch"]),"Tethys Search",production=True,selected=True,
         replacement=family_visual_settings(["sepiasearch"]))
    boot_profile(image,"private")
    # The upstream using_tor_proxy check requires a real external Tor
    # connection. A network-none fixture cannot satisfy it. The exact
    # Tor config is checked by q_settings_check; guest startup is separate.
    print(json.dumps({"scope":"profile_engine_boot","profile":"tor","status":"live_proxy_required"}),flush=True)

if __name__=="__main__":
    main()
