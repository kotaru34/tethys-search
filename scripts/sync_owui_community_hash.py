#!/usr/bin/env python3
"""Rotate the Community native-search source pin on a manual Docker deployment.

Only the exact reviewed artifact (allowing AST-equivalent editor formatting)
can be admitted. Reuse the current image, volumes and container configuration.
No application DB writes, credentials on stdout/argv or new dependencies.
"""
import argparse
import copy
import hashlib
import http.client
import json
import re
import socket
import subprocess
import sys
import time
from urllib.parse import urlencode

from build_owui_simple_tool import build
from update_owui_simple_tool import equivalent, FUNCTIONS, grants_equal, request

KEY = "TETHYS_COMMUNITY_SEARCH_NATIVE_SHA256"
ID_KEY = "TETHYS_COMMUNITY_SEARCH_NATIVE_ID"
SOCKET = "/var/run/docker.sock"
NAME = "open-webui"

PROBE = r"""
import asyncio, json, os
from open_webui.models.tools import Tools
from open_webui.utils.tethys_community_access import native_source_allowed, native_search_id
async def run():
    t = await Tools.get_tool_by_id("tethys_search")
    if t is None:
        raise ValueError("tool_missing")
    print("TETHYS_RECEIPT " + json.dumps({
        "id": t.id, "source": t.content, "active": t.is_active,
        "specs": t.specs, "owner": t.user_id,
        "grants": [g.model_dump(mode="json") for g in t.access_grants],
        "configured_id": native_search_id(),
        "configured_hash": os.environ.get("TETHYS_COMMUNITY_SEARCH_NATIVE_SHA256"),
        "policy_accepts": native_source_allowed(t.id, t.content),
    }, ensure_ascii=True))
asyncio.run(run())
"""

class Failure(RuntimeError):
    pass

def need(ok, code):
    if not ok:
        raise Failure(code)

def docker(*args):
    try:
        p = subprocess.run(["docker", "--host", "unix://" + SOCKET, *args],
                           capture_output=True, text=True, timeout=100)
    except (OSError, subprocess.TimeoutExpired):
        raise Failure("docker_command_failed") from None
    need(p.returncode == 0, "docker_" + args[0] + "_failed")
    return p.stdout

def inspect(name):
    rows = json.loads(docker("inspect", "--type", "container", name))
    need(isinstance(rows, list) and len(rows) == 1, "container_inspect_schema")
    return rows[0]

def env_map(env):
    need(isinstance(env, list), "environment_schema")
    pairs = [x.split("=", 1) for x in env]
    need(all(len(x)==2 for x in pairs), "environment_schema")
    result = dict(pairs)
    need(len(result)==len(env), "duplicate_environment_key")
    return result

def preflight(info):
    cfg, host = info["Config"], info["HostConfig"]
    env = env_map(cfg["Env"])
    need(info["State"]["Running"] is True, "container_not_running")
    need(env.get(ID_KEY)=="tethys_search" and re.fullmatch(r"[a-f0-9]{64}",env.get(KEY,"")) is not None,
         "community_native_pin_missing")
    need(not any(k.startswith("com.docker.compose.") for k in (cfg.get("Labels") or {})), "compose_managed_container")
    need(host.get("NetworkMode") in ("default","bridge") and set(info["NetworkSettings"]["Networks"])=={"bridge"},
         "unsupported_network_configuration")
    network=info["NetworkSettings"]["Networks"]["bridge"]
    need(not network.get("IPAMConfig") and not network.get("Links") and not network.get("Aliases"),
         "custom_network_endpoint")
    need(not host.get("AutoRemove") and not host.get("ContainerIDFile") and not host.get("VolumesFrom"),
         "unsupported_container_configuration")
    need(host.get("RestartPolicy",{}).get("Name") in ("unless-stopped","no",""),"unsupported_restart_policy")
    need(any(m.get("Destination")=="/app/backend/data" and m.get("RW") is True
             for m in info.get("Mounts",[])), "persistent_data_mount_required")
    need(re.fullmatch(r"sha256:[a-f0-9]{64}",info["Image"]) is not None,"immutable_image_required")
    return env[KEY]

def probe(name):
    raw=docker("exec","-w","/app/backend",name,"python3","-B","-c",PROBE)
    rows=[line[len("TETHYS_RECEIPT "):] for line in raw.splitlines() if line.startswith("TETHYS_RECEIPT ")]
    need(len(rows)==1 and len(rows[0])<=2*1024*1024,"tool_probe_receipt")
    return json.loads(rows[0])

def digest_checked(row,expected):
    need(row.get("id")=="tethys_search" and row.get("configured_id")=="tethys_search"
         and row.get("active") is True and isinstance(row.get("grants"),list),"tool_registry_preflight")
    source=row.get("source")
    need(equivalent(source,expected),"installed_source_not_reviewed")
    names={x.get("name") or (x.get("function") or {}).get("name") for x in row.get("specs",[])}
    need(names==FUNCTIONS,"tool_specs_mismatch")
    return hashlib.sha256(source.encode()).hexdigest()

def payload(info,digest):
    cfg=copy.deepcopy(info["Config"])
    cfg["Image"]=info["Image"]
    cfg["Env"]=[KEY+"="+digest if x.startswith(KEY+"=") else x for x in cfg["Env"]]
    return {**cfg,"HostConfig":copy.deepcopy(info["HostConfig"])}

def mount_signature(info):
    return sorted(json.dumps({k:m.get(k) for k in ("Type","Name","Source","Destination","Driver","Mode","RW","Propagation")},
                             sort_keys=True) for m in info.get("Mounts",[]))

def verify_clone(old,new,digest):
    need(old["Image"]==new["Image"],"image_changed")
    a,b=copy.deepcopy(old["Config"]),copy.deepcopy(new["Config"])
    ae,be=env_map(a.pop("Env")),env_map(b.pop("Env"))
    ae[KEY]=digest
    a.pop("Image",None); b.pop("Image",None)
    need(ae==be and a==b,"container_config_changed")
    ha,hb=copy.deepcopy(old["HostConfig"]),copy.deepcopy(new["HostConfig"])
    # The Engine create API materializes an unset OomKillDisable as false.
    # Both values allow the OOM killer; explicit true is never normalized.
    for h in (ha,hb):
        if h.get("OomKillDisable") is None:
            h["OomKillDisable"]=False
    need(ha==hb,"host_config_changed")
    need(mount_signature(old)==mount_signature(new),"mounts_changed")

class UnixHTTP(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("localhost",timeout=60)
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)

def create(name,body):
    conn=UnixHTTP()
    try:
        conn.request("POST","/containers/create?"+urlencode({"name":name}),
                     body=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
        resp=conn.getresponse()
        raw=resp.read(1024*1024+1)
        need(resp.status==201 and len(raw)<=1024*1024,"docker_create_failed")
        cid=json.loads(raw).get("Id","")
        need(re.fullmatch(r"[a-f0-9]{64}",cid) is not None,"docker_create_receipt")
        return cid
    finally:
        conn.close()

def wait_ready(port,container,seconds=180):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        state=inspect(container)["State"]
        if not state["Running"]:
            raise Failure("replacement_stopped")
        try:
            if request(port,"/api/version").get("version")=="0.14.0":
                if (state.get("Health") or {}).get("Status","healthy")=="healthy":
                    return
        except (OSError,ValueError):
            pass
        time.sleep(2)
    raise Failure("replacement_health_timeout")

def check_activation(before,after,expected,digest):
    need(digest_checked(after,expected)==digest and after.get("configured_hash")==digest
         and after.get("policy_accepts") is True,"community_pin_not_accepted")
    need(after.get("owner")==before.get("owner") and grants_equal(after.get("grants"),before.get("grants")),
         "tool_access_grants_changed")

def sync(expected,port=3000,container=NAME,*,inspect_fn=inspect,probe_fn=probe,
         create_fn=create,docker_fn=docker,ready_fn=wait_ready,stamp=None):
    old=inspect_fn(container)
    old_pin=preflight(old)
    bindings=old["HostConfig"].get("PortBindings",{}).get("8080/tcp") or []
    need(any(x.get("HostPort")==str(port) for x in bindings),"webui_port_binding_mismatch")
    before=probe_fn(container)
    digest=digest_checked(before,expected)
    need(before.get("configured_hash")==old_pin,"runtime_environment_mismatch")
    if old_pin==digest:
        check_activation(before,before,expected,digest)
        return {"status":"community_pin_already_current","source_sha256":digest,"live_chat_test":"pending"}
    stamp=stamp or time.strftime("%Y%m%d%H%M%S",time.gmtime())
    stage=container+"-pin-stage-"+stamp
    backup=container+"-prepin-"+stamp
    cid=None
    try:
        cid=create_fn(stage,payload(old,digest))
        verify_clone(old,inspect_fn(cid),digest)
        # Recheck source immediately before downtime; never approve an edit
        # that happened after the source comparison.
        check=probe_fn(container)
        need(digest_checked(check,expected)==digest and grants_equal(check["grants"],before["grants"]),
             "tool_changed_during_preflight")
        docker_fn("stop","--time","30",old["Id"])
        docker_fn("rename",old["Id"],backup)
        docker_fn("rename",cid,container)
        docker_fn("start",cid)
        ready_fn(port,cid)
        verify_clone(old,inspect_fn(cid),digest)
        check_activation(before,probe_fn(container),expected,digest)
    except BaseException as exc:
        # The rollback container uses the same original data / PostgreSQL.
        # Remove only the new container, never volumes or named data.
        try:
            if cid:
                if inspect_fn(cid)["State"]["Running"]:
                    docker_fn("stop","--time","30",cid)
                docker_fn("rm",cid)
            current=inspect_fn(old["Id"])
            if current["Name"]!="/"+container:
                docker_fn("rename",old["Id"],container)
            if not current["State"]["Running"]:
                docker_fn("start",old["Id"])
        except BaseException:
            raise Failure("rollback_failed_review_containers") from None
        raise Failure(str(exc) if isinstance(exc,Failure) else "pin_sync_failed_rolled_back") from None
    return {"status":"community_native_pin_synced","source_sha256":digest,
            "rollback_container":backup,"image_mounts_config_preserved":True,
            "access_grants_preserved":True,"community_policy_accepts":True,
            "live_chat_test":"pending"}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=3000)
    args=parser.parse_args()
    try:
        need(1<=args.port<=65535,"invalid_port")
        expected,_=build()
        need(request(args.port,"/api/version").get("version")=="0.14.0","unsupported_webui_version")
        print(json.dumps(sync(expected,args.port),sort_keys=True))
    except (Failure,OSError,ValueError,TypeError,KeyError,AttributeError,StopIteration,SyntaxError) as exc:
        code=str(exc) if isinstance(exc,Failure) else type(exc).__name__
        print(json.dumps({"status":"community_pin_sync_not_verified","error":code}))
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
