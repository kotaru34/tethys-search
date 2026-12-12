"""Read-only existing-client check inside the actual Open WebUI namespace.

Consumes reviewed generated tool and fixed public smoke code from stdin.
No registry writes, export, config replacement, restart or image upload.
"""
import asyncio
import contextlib
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import stat
import sys
import types

CONFIG=Path("/app/backend/data/tethys-search")
LIMIT=512*1024
NAMES={"client.json":8192,"ca.pem":65536,"model.secret":128,"consent.secret":128}
STATUSES={"ok","partial","ambiguous","no_results","insufficient","invalid_request","blocked","rate_limited","unavailable","unsupported","rejected","conflicting"}
CHECKS={"private_blocked","tor_blocked","native_tech","image","video","lookup","fetch","pdf_roundtrip","visual_url_denial"}
LABELS={"private","tor","tech","image","video","lookup","fetch","pdf","visual_url_denial"}
PROFILE_CHECKS={"private_search","tor_search","private_pdf_denied","tor_pdf_denied","private_image","tor_image","private_fetch","tor_fetch","tor_onion_fetch","tor_onion_search","tor_v2_denied","tor_science_lookup","tor_invalid_profile_preserved","private_document_lookup","tor_document_lookup"}
PROFILE_LABELS=PROFILE_CHECKS

def need(ok,code):
    if not ok:
        raise ValueError(code)

def installed_version(package=Path("/app/package.json")):
    # v0.13.4 Dockerfile copies package.json + backend, not necessarily
    # an installed open-webui distribution. Mirror its source-mode version
    # metadata without importing the application or initializing its DB.
    try:
        with package.open("rb") as stream:
            raw=stream.read(256*1024+1)
        need(1<=len(raw)<=256*1024,"version_metadata")
        row=json.loads(raw)
        need(isinstance(row,dict) and isinstance(row.get("version"),str),"version_metadata")
        return row["version"]
    except FileNotFoundError:
        return importlib.metadata.version("open-webui")

def check_config(path):
    st=path.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,"existing_client_directory")
    for name,limit in NAMES.items():
        st=(path/name).lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o600 and 1<=st.st_size<=limit,"existing_client_file")

def parse(raw):
    need(1<=len(raw)<=LIMIT,"bundle_size")
    row=json.loads(raw)
    need(isinstance(row,dict) and set(row) in ({"code","smoke"},{"code","smoke","mode"}) and row.get("mode","standard") in ("standard","profiles"),"bundle_schema")
    for name in ("code","smoke"):
        need(isinstance(row[name],str) and 1<=len(row[name].encode())<=256*1024,"code_budget")
        compile(row[name],"tethys_"+name,"exec")
    return row

def summary(result,mode="standard"):
    need(isinstance(result,dict) and isinstance(result.get("checks"),dict) and isinstance(result.get("probes"),dict),"smoke_schema")
    checks=result["checks"]
    expected=PROFILE_CHECKS if mode=="profiles" else CHECKS
    labels=PROFILE_LABELS if mode=="profiles" else LABELS
    need(set(checks)<=expected and all(type(v) is bool for v in checks.values()),"smoke_schema")
    probes={}
    for label,row in result["probes"].items():
        need(label in labels and isinstance(row,dict),"smoke_schema")
        safe={}
        if isinstance(row.get("status"),str) and row["status"] in STATUSES:
            safe["status"]=row["status"]
        for k in ("elapsed_ms","results","evidence","video_page_references","page_count","http_status","chars","fetched_documents"):
            if type(row.get(k)) is int and 0<=row[k]<=1000000:
                safe[k]=row[k]
        probes[label]=safe
    core=expected-({"private_image","tor_image"} if mode=="profiles" else {"image","video"})
    complete=core<=set(checks) and all(checks[k] for k in core)
    status="owui_client_ready" if complete and set(checks)==expected and all(checks.values()) else "owui_client_ready_media_review" if complete else "owui_smoke_failed"
    return {"status":status,"checks":checks,"probes":probes}

def run(row,path=CONFIG):
    check_config(path)
    mod=types.ModuleType("tethys_product_check")
    sys.modules[mod.__name__]=mod
    try:
        # The reviewed generated source is tested, not arbitrary stored
        # registry code. Silence incidental imports/diagnostics.
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            exec(compile(row["code"],"tethys_search.py","exec"),mod.__dict__)
            mod.CONFIG_DIR=path
            exec(compile(row["smoke"],"native_smoke.py","exec"),mod.__dict__)
            result=asyncio.run(mod.native_smoke())
        return summary(result,row.get("mode","standard"))
    finally:
        sys.modules.pop(mod.__name__,None)

def main():
    report={"checkpoint":"C008ProductNativeCheck","status":"owui_smoke_failed",
            "registry_mutated":False,"client_config_mutated":False}
    try:
        version=installed_version()
        need(version=="0.13.4","unsupported_open_webui_version")
        report["version_verified"]=True
        row=parse(sys.stdin.buffer.read(LIMIT+1))
        report["candidate_sha256"]=hashlib.sha256(row["code"].encode()).hexdigest()
        report.update(run(row))
    except Exception as exc:
        report["error_type"]=type(exc).__name__
        report["error"]="product_native_check_failed"
    print("TETHYS_PRODUCT_NATIVE_CHECK "+json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("owui_client_ready","owui_client_ready_media_review") else 1

if __name__=="__main__":
    sys.exit(main())
