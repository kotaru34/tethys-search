"""Run in the existing Open WebUI namespace. No app restart or credential export.
Exact pinned upstream v0.13.4 registry transaction and local rollback record.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

TOOL_ID="tethys_search"
ROOT=Path("/app/backend/data/tethys-search")
def need(ok,code):
    if not ok:
        raise ValueError(code)

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))

def protected(value):
    # Compare existing ownership, name, activation and ACL without
    # emitting identifiers, grants, or unrelated records.
    return digest(canonical({"id":value.id,"owner":value.user_id,"name":value.name,
        "active":value.is_active,"created_at":value.created_at,
        "grants":sorted(canonical(g.model_dump(mode="json")) for g in value.access_grants)}))

def record(value):
    return {"content":value.content,"meta":value.meta.model_dump(mode="json"),
            "specs":value.specs,"version_id":value.version_id}

def save_private(path,value):
    raw=canonical(value).encode("utf-8")
    need(len(raw)<1024*1024,"backup_budget")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())

def load_private(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as stream:
        st=os.fstat(stream.fileno())
        need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o600 and st.st_size<1024*1024,"backup_permissions")
        return json.load(stream)

def formatted_prior_hashes(prior,replace_imports):
    # The pinned Open WebUI ToolkitEditor automatically formats Python
    # via /utils/code/format (black.format_str with default Mode) on save.
    # Reproduce that exact transformation on the known Git source, never
    # normalize an unknown live source or discard actual semantic changes.
    import black
    need(prior["revision"]=="b7003c134e6ac0da90e993f277ce5267d166c4cd","invalid_formatted_prior_pin")
    source=prior["source"]
    need(isinstance(source,str) and len(source)<=256*1024,"formatted_prior_budget")
    formatted=replace_imports(black.format_str(source,mode=black.Mode()))
    return {digest(v):prior["revision"] for v in (formatted,formatted.rstrip("\n"),formatted.rstrip("\n")+"\n")}

def exact_schema(specs):
    if len(specs)!=1 or specs[0].get("name")!="search_web":
        return False
    props={k:v for k,v in specs[0]["parameters"]["properties"].items() if not k.startswith("__")}
    return (len(props)==18 and set(props["category"]["enum"])=={"standard","wiki","git","tech","image","video","science","news","packages","community"}
        and "artwork" in props["mode"]["enum"])

async def main(payload,report):
    from open_webui.env import VERSION
    need(VERSION=="0.13.4","unsupported_open_webui_version")
    report["version_verified"]=True
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.tools import Tools as registry
    from open_webui.utils.plugin import load_tool_module_by_id,replace_imports
    from open_webui.utils.tools import get_tool_specs
    revision=payload["revision"]
    need(re.fullmatch(r"[a-f0-9]{40}",revision) is not None,"invalid_revision")
    action=payload["action"]
    code=replace_imports(payload["code"])
    known=payload["known_sources"]
    need(isinstance(known,dict) and 1<=len(known)<=123 and all(re.fullmatch(r"[a-f0-9]{64}",k) and re.fullmatch(r"[a-f0-9]{40}",v) for k,v in known.items()),"invalid_historical_catalog")
    formatted=formatted_prior_hashes(payload["formatted_prior"],replace_imports)
    known=known|formatted
    current=await registry.get_tool_by_id(TOOL_ID)
    need(current is not None and current.is_active and isinstance(current.content,str),"existing_tool_required")
    old_pin=known.get(digest(current.content))
    report["old_matches"]=old_pin is not None
    report["new_matches"]=current.content==code
    report["source_sha256"]=digest(current.content)
    report["historical_sources_checked"]=len(known)
    if old_pin:
        report["matched_previous_revision"]=old_pin
        report["matched_editor_format"]=digest(current.content) in formatted
    need(old_pin is not None or current.content==code,"existing_tool_source_drift")
    module,frontmatter,source_module=await load_tool_module_by_id(TOOL_ID,content=code)
    specs=get_tool_specs(module)
    need(exact_schema(specs),"native_schema_mismatch")
    report["schema_verified"]=True
    report["model_fields"]=18
    if action=="inspect":
        report["status"]="inspection_ready"
        return
    need(ROOT.is_dir() and not ROOT.is_symlink(),"existing_client_config_required")
    directory=ROOT/"native-updates"
    directory.mkdir(mode=0o700,exist_ok=True)
    st=directory.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,"backup_directory_permissions")
    path=directory/(revision+".json")
    if action=="apply" and current.content==code:
        report["status"]="already_current"
        return
    if action=="apply":
        # Synthetic public smoke before touching the database. Existing
        # configured HTTPS client only; no external visual uploads.
        exec(compile(payload["smoke"],"native_smoke.py","exec"),source_module.__dict__)
        smoke=await source_module.native_smoke()
        report["smoke"]={"status":smoke.get("status"),"checks":smoke.get("checks",{}),
                         "probes":{k:{f:v for f,v in row.items() if f in
                                   ("status","elapsed_ms","results","evidence","video_page_references","http_status","page_count")}
                                   for k,row in smoke.get("probes",{}).items()}}
        need(smoke.get("status") in ("owui_client_ready","owui_client_ready_media_review"),"candidate_smoke_failed")
    else:
        need(action=="rollback","invalid_action")
    # Use the same row lock and history writer as the pinned upstream
    # update_tool_by_id. No SQL string interpolation or broad table updates.
    # This avoids a check/write race, even with session sharing disabled.
    async with get_async_db_context() as session:
        row=await registry._lock_tool(session,TOOL_ID)
        need(row is not None,"existing_tool_required")
        latest=await registry._to_tool_model(row,db=session)
        need(record(latest)==record(current) and protected(latest)==protected(current),"concurrent_tool_edit")
        fingerprint=protected(latest)
        if action=="apply":
            meta=latest.meta.model_dump(mode="json")
            meta["manifest"]=frontmatter
            meta["has_user_valves"]=hasattr(module,"UserValves")
            new={"content":code,"meta":meta,"specs":specs}
            backup={"revision":revision,"protected":fingerprint,"old":record(latest),"new":new}
            save_private(path,backup)
            await registry._write_tool(session,row,new|{"commit_message":"Tethys Search "+revision[:12]},module=module)
        else:
            backup=load_private(path)
            need(backup["revision"]==revision and backup["protected"]==fingerprint,"rollback_record_mismatch")
            need(all(record(latest)[k]==v for k,v in backup["new"].items()),"rollback_source_drift")
            previous=backup["old"]
            old=previous["content"]
            need(digest(old) in known,"rollback_old_source_mismatch")
            old_module,_,_=await load_tool_module_by_id(TOOL_ID,content=old)
            await registry._write_tool(session,row,{k:previous[k] for k in ("content","meta","specs")}|{"commit_message":"Tethys Search rollback "+revision[:12]},module=old_module)
        await session.flush()
        verified=await registry._to_tool_model(row,db=session)
        expected=code if action=="apply" else old
        need(verified.content==expected and protected(verified)==fingerprint,"tool_postflight")
        await session.commit()
    # The live v0.13.4 get_tools compares cached content to DB source on
    # each call. No need to restart or mutate an unrelated model.
    final=await registry.get_tool_by_id(TOOL_ID)
    need(final is not None and final.content==expected and protected(final)==fingerprint,"tool_postcommit_review")
    report["source_sha256"]=digest(final.content)
    report["ownership_access_unchanged"]=True
    report["status"]="updated" if action=="apply" else "rolled_back"
    report["actual_chat_call"]="pending"

if __name__=="__main__":
    report={"checkpoint":"C008OW19","status":"update_failed"}
    try:
        os.umask(0o077)
        payload=json.load(sys.stdin)
        asyncio.run(main(payload,report))
    except Exception as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)):
            report["error"]=str(exc)
    print("TETHYS_UPDATE_RECEIPT "+json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    sys.exit(0 if report["status"] in ("updated","already_current","inspection_ready","rolled_back") else 1)
