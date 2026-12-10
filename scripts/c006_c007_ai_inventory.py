#!/usr/bin/env python3
"""Read-only operator inventory. No env, mount source paths, or credentials in output."""
import argparse
import grp
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess as sp
import sys

def run(*args):
    p=sp.run(args,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=20)
    if p.returncode!=0 or len(p.stdout)>8*1024*1024:
        raise ValueError("inventory_command")
    return p.stdout

def mount_risk(row):
    # A Docker socket or broad writable host bind can defeat UID isolation.
    # Do not expose source paths in the receipt.
    source=row.get("Source","")
    dest=row.get("Destination","")
    return (any(isinstance(x,str) and x.endswith("/docker.sock") for x in (source,dest))
            or row.get("Type")=="bind" and (source in ("/","/etc","/run","/var/run","/proc","/sys","/root","/var/lib/docker")
            or isinstance(source,str) and source.startswith(("/etc/tethys","/run/tethys","/root/"))))

def container_summary(row):
    h=row.get("HostConfig",{})
    c=row.get("Config",{})
    mounts=row.get("Mounts",[])
    user=c.get("User","")
    caps=h.get("CapAdd") or []
    return {"runs_as_root_or_unspecified":not user or user.split(":")[0] in ("0","root"),
            "privileged":h.get("Privileged") is True,
            "host_pid":h.get("PidMode")=="host",
            "host_network":h.get("NetworkMode")=="host",
            "host_user_namespace":h.get("UsernsMode")=="host",
            "dangerous_cap_add":bool(set(caps)&{"ALL","SYS_ADMIN","SYS_PTRACE","DAC_OVERRIDE","DAC_READ_SEARCH"}),
            "sensitive_bind_or_docker_socket":any(mount_risk(m) for m in mounts),
            "no_new_privileges":any(x in ("no-new-privileges","no-new-privileges:true") for x in h.get("SecurityOpt") or [])}

def account_summary(name):
    try:
        p=pwd.getpwnam(name)
    except KeyError:
        return {"present":False}
    groups={grp.getgrgid(g).gr_name for g in os.getgrouplist(name,p.pw_gid)}
    return {"present":True,"root_uid":p.pw_uid==0,"privileged_group":bool(groups&{"root","sudo","wheel","docker","lxd","incus","libvirt","disk"}),
            "docker_group":"docker" in groups,"sudo_group":bool(groups&{"sudo","wheel"})}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--shell-user",required=True,help="actual host account used by the model's shell tool")
    args=parser.parse_args()
    report={"checkpoint":"C008-ai-inventory","status":"inventory_failed"}
    try:
        if os.geteuid()!=0:
            raise ValueError("root_required")
        report["shell_account"]=account_summary(args.shell_user)
        summaries=[]
        docker=shutil.which("docker")
        if docker:
            rows=run(docker,"ps","--format","{{.ID}} {{.Names}} {{.Image}}").decode().splitlines()
            for row in rows[:100]:
                fields=row.split(maxsplit=2)
                if len(fields)!=3:
                    continue
                cid,name,image=fields
                label=(name+" "+image).casefold().replace("_","-")
                if not any(x in label for x in ("open-webui","openwebui","yuki")):
                    continue
                # Inspect in memory only. Do not print Config.Env, labels, or mount paths.
                payload=json.loads(run(docker,"inspect",cid))
                if not isinstance(payload,list) or len(payload)!=1:
                    raise ValueError("container_inspect")
                summaries.append(container_summary(payload[0]))
        report["application_containers"]=summaries
        a=report["shell_account"]
        report["obvious_privilege_risk"]=bool(a.get("root_uid") or a.get("privileged_group") or any(
            x["privileged"] or x["host_pid"] or x["dangerous_cap_add"] or x["sensitive_bind_or_docker_socket"] for x in summaries))
        report["status"]="inventory_ready_manual_trust_review_required"
        report["limitations"]=["not_effective_sudo_policy","not_complete_shell_execution_identity","not_container_escape_assessment","not_end_user_authentication"]
    except Exception as exc:
        report["error_type"]=type(exc).__name__
        report["error"]="inventory_failed"
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"]=="inventory_ready_manual_trust_review_required" else 1

if __name__=="__main__":
    sys.exit(main())
