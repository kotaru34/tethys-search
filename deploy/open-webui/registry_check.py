"""Read the one known registered tool in the pinned local SQLite registry.

No app import, migrations, stored-code execution, credentials, chat data,
registry mutation or network request. SQLite may use its normal WAL read
coordination. Custom database configuration is intentionally unsupported.
"""
import ast
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

DATA=Path("/app/backend/data")
LIMIT=256*1024
FIELDS=frozenset(("operation","profile","query","category","language","market","url",
    "mode","hint","crop","max_results","max_chars","fetch_top","attachment_index",
    "offset","section","refresh","video_scope"))
TOOL_ID="tethys_search"

def need(ok,code):
    if not ok:
        raise ValueError(code)

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def normalized(text):
    # Only tolerate editor line-ending / final-newline normalization.
    return text.replace("\r\n","\n").rstrip("\n")

def installed_version(package=Path("/app/package.json")):
    try:
        with package.open("rb") as stream:
            raw=stream.read(LIMIT+1)
        need(1<=len(raw)<=LIMIT,"version_metadata")
        row=json.loads(raw)
        need(isinstance(row,dict) and isinstance(row.get("version"),str),"version_metadata")
        return row["version"]
    except FileNotFoundError:
        return importlib.metadata.version("open-webui")

def database_path(env, data=DATA):
    need(Path(env.get("DATA_DIR",str(data))).resolve()==data.resolve(),"unsupported_database")
    # Do not connect to a stale default SQLite file if OWUI uses an
    # alternate backend assembled from environment variables.
    need(not any(env.get(k) for k in ("DATABASE_USER","DATABASE_PASSWORD",
        "DATABASE_HOST","DATABASE_PORT","DATABASE_NAME","DATABASE_SCHEMA")),"unsupported_database")
    need(env.get("DATABASE_TYPE") in (None,"","sqlite","sqlite+aiosqlite"),"unsupported_database")
    db=data/"webui.db"
    allowed={"sqlite:///"+str(db),"sqlite+aiosqlite:///"+str(db)}
    need("DATABASE_URL" not in env or env["DATABASE_URL"] in allowed,"unsupported_database")
    need(db.resolve()==db and stat.S_ISREG(db.lstat().st_mode),"database_path")
    return db

REQUEST_LIMIT=6*LIMIT+2048

def parse_expected(raw):
    need(1<=len(raw)<=REQUEST_LIMIT,"request_budget")
    row=json.loads(raw)
    need(isinstance(row,dict) and set(row) in ({"exact","normalized"},{"exact","normalized","source"}) and
         all(isinstance(row[k],str) and re.fullmatch(r"[a-f0-9]{64}",row[k]) for k in ("exact","normalized")),"expected_schema")
    if "source" in row:
        source=row["source"]
        need(isinstance(source,str) and 1<=len(source.encode("utf-8"))<=LIMIT and
             digest(source)==row["exact"] and digest(normalized(source))==row["normalized"],"expected_schema")
    return row

def source_diagnostics(stored,expected):
    """Report only hashes, lengths, comparison flags and line coordinates."""
    a,b=normalized(expected),normalized(stored)
    left,right=a.split("\n"),b.split("\n")
    prefix=0
    while prefix<min(len(left),len(right)) and left[prefix]==right[prefix]:
        prefix+=1
    suffix=0
    while suffix<min(len(left),len(right))-prefix and left[-1-suffix]==right[-1-suffix]:
        suffix+=1
    out={"stored_sha256":digest(stored),"expected_sha256":digest(expected),
         "stored_bytes":len(stored.encode("utf-8")),"expected_bytes":len(expected.encode("utf-8")),
         "stored_lines":len(right),"expected_lines":len(left),
         "first_different_line":prefix+1 if left!=right else None,
         "expected_differing_lines":len(left)-prefix-suffix,
         "stored_differing_lines":len(right)-prefix-suffix,
         "common_suffix_lines":suffix,
         "outer_whitespace_equivalent":a.strip()==b.strip(),
         "trailing_space_equivalent":"\n".join(x.rstrip(" \t") for x in left).strip()==
                                     "\n".join(x.rstrip(" \t") for x in right).strip(),
         "stored_bom":stored.startswith("\ufeff"),"ast_equivalent":False,
         "stored_syntax_valid":False}
    try:
        stored_tree=ast.parse(stored)
        out["stored_syntax_valid"]=True
        out["ast_equivalent"]=ast.dump(stored_tree,include_attributes=False)==ast.dump(ast.parse(expected),include_attributes=False)
    except (SyntaxError,ValueError,TypeError,RecursionError,MemoryError):
        pass
    return out

def spec_check(raw):
    if not isinstance(raw,str):
        return False
    try:
        specs=json.loads(raw)
        if not isinstance(specs,list) or len(specs)!=1 or not isinstance(specs[0],dict):
            return False
        spec=specs[0]
        if spec.get("name")!="search_web":
            return False
        params=spec.get("parameters")
        if not isinstance(params,dict) or not isinstance(params.get("properties"),dict):
            return False
        props={k:v for k,v in params["properties"].items() if not k.startswith("__")}
        return (set(props)==FIELDS and params.get("required")==["operation"] and
                isinstance(props["crop"],dict) and props["crop"].get("type")=="array" and
                isinstance(props["max_results"],dict) and props["max_results"].get("type")=="integer")
    except (ValueError,TypeError,KeyError,RecursionError):
        return False

def inspect_registry(path, expected):
    # Do not use immutable=1: it can miss committed WAL changes.
    conn=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=3)
    try:
        conn.execute("PRAGMA query_only=ON")
        # Fixed row and columns only; never load valves, users, models,
        # chats or unrelated plugin source. Bound each returned field.
        row=conn.execute(
            "SELECT CASE WHEN length(CAST(content AS BLOB))<=? THEN content END,"
            "CASE WHEN length(CAST(specs AS BLOB))<=? THEN specs END,is_active "
            "FROM tool WHERE id=?",(LIMIT,LIMIT,TOOL_ID)).fetchone()
    finally:
        conn.close()
    checks={"registered":row is not None,"active":False,"exact_source":False,
            "editor_newline_equivalent":False,"version_0_8_0":False,"stored_spec":False}
    if row is not None:
        source,specs,active=row
        checks["active"]=type(active) is int and active==1
        if isinstance(source,str) and 1<=len(source.encode("utf-8"))<=LIMIT:
            checks["exact_source"]=digest(source)==expected["exact"]
            checks["editor_newline_equivalent"]=digest(normalized(source))==expected["normalized"]
            header=source[:2048].replace("\r\n","\n").split('"""',2)
            checks["version_0_8_0"]=len(header)>=3 and re.search(r"(?m)^version: 0\.8\.0[ \t]*$",header[1]) is not None
        checks["stored_spec"]=spec_check(specs)
    ready=all(checks[k] for k in ("registered","active","version_0_8_0","stored_spec")) and (
        checks["exact_source"] or checks["editor_newline_equivalent"])
    result={"status":"registered_source_verified" if ready else "registry_review_required","checks":checks}
    if "source" in expected and row is not None and isinstance(row[0],str) and 1<=len(row[0].encode("utf-8"))<=LIMIT:
        result["source_diagnostics"]=source_diagnostics(row[0],expected["source"])
    return result

def main():
    report={"checkpoint":"C009CoreRegistry","status":"registry_review_required",
            "registry_mutated":False,"stored_code_executed":False,"model_binding_verified":False}
    try:
        need(installed_version()=="0.13.4","unsupported_open_webui_version")
        report["version_verified"]=True
        expected=parse_expected(sys.stdin.buffer.read(REQUEST_LIMIT+1))
        report.update(inspect_registry(database_path(os.environ),expected))
    except Exception as exc:
        report["error_type"]=type(exc).__name__
        report["error"]=str(exc) if isinstance(exc,ValueError) and str(exc) in (
            "unsupported_database","database_path","unsupported_open_webui_version","version_metadata",
            "request_budget","expected_schema") else "registry_check_failed"
    print("TETHYS_C009_REGISTRY "+json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="registered_source_verified" else 1

if __name__=="__main__":
    sys.exit(main())
