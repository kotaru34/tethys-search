#!/usr/bin/env python3
"""Update only the existing native Tethys Search tool via the OWUI 0.14 API.

Run on the Core host (loopback only). No registry SQL, credential in argv,
Search VM access, or access-grant/model mutations. Community deployments
must use --sync-community to rotate the reviewed SHA-256 container pin.
"""
import argparse
import ast
import getpass
import hashlib
import json
import os
from pathlib import Path
import tempfile
import re
import sys
import urllib.error
import urllib.request
from build_owui_simple_tool import build

TOOL_PATH = "/api/v1/tools/id/tethys_search"
FUNCTIONS = {"search_web", "lookup", "search_images", "search_videos", "read_webpage", "read_pdf", "reverse_image"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request(port, path, token=None, body=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    headers = {"Accept":"application/json"}
    if token:
        headers["Authorization"]="Bearer "+token
    if body is not None:
        headers["Content-Type"]="application/json"
    req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,
        data=json.dumps(body).encode() if body is not None else None,headers=headers)
    with opener.open(req,timeout=60) as response:
        raw=response.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:
        raise ValueError("response_budget")
    row=json.loads(raw)
    if not isinstance(row,dict):
        raise ValueError("response_schema")
    return row

def version(source):
    found=re.search(r"(?m)^version: (0\.9\.\d+)\s*$",source or "")
    return found[1] if found else None

def surface(source):
    tree=ast.parse(source)
    tool=next(n for n in reversed(tree.body) if isinstance(n,ast.ClassDef) and n.name=="Tools")
    return {n.name for n in tool.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and not n.name.startswith("_")}

def equivalent(a,b):
    if not isinstance(a,str) or not isinstance(b,str) or version(a)!=version(b):
        return False
    return ast.dump(ast.parse(a),include_attributes=False)==ast.dump(ast.parse(b),include_attributes=False)

def form(before,content):
    return {"id":"tethys_search","name":before["name"],"content":content,"meta":before["meta"],
            "commit_message":"Tethys Search "+version(content)+" native adapter"}

def backup_tool(before):
    directory=Path.home()/".local/state/tethys-search"
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="native-rollback-",suffix=".json",dir=directory)
    with os.fdopen(fd,"w") as stream:
        json.dump([{"id":before["id"],"name":before["name"],"content":before["content"],"meta":before["meta"]}],stream)
    print("Local rollback copy: "+path,file=sys.stderr)

def grants_equal(a,b):
    if not isinstance(a,list) or not isinstance(b,list):
        return False
    return sorted(json.dumps(x,sort_keys=True) for x in a)==sorted(json.dumps(x,sort_keys=True) for x in b)

def update(port,token,content,api=request,backup=None):
    if api(port,"/api/version").get("version")!="0.14.0":
        raise ValueError("unsupported_webui_version")
    before=api(port,TOOL_PATH,token)
    source=before.get("content")
    if (before.get("id")!="tethys_search" or before.get("write_access") is not True
            or before.get("is_active") is not True or version(source) is None
            or surface(source)!=FUNCTIONS):
        raise ValueError("existing_tool_preflight")
    if not isinstance(before.get("access_grants"),list) or not isinstance(before.get("meta"),dict):
        raise ValueError("existing_tool_metadata")
    if not equivalent(source,content):
        # The normal update endpoint records the old source in the existing
        # Workspace tool history and rebuilds the runtime module and specs.
        if backup is not None:
            backup(before)
        api(port,TOOL_PATH+"/update",token,form(before,content))
    after=api(port,TOOL_PATH,token)
    specs=after.get("specs")
    names={x.get("name") or (x.get("function") or {}).get("name") for x in specs} if isinstance(specs,list) else set()
    if (after.get("id")!=before["id"] or after.get("name")!=before["name"]
            or after.get("user_id")!=before.get("user_id") or after.get("is_active") is not True
            or not grants_equal(after.get("access_grants"),before["access_grants"])
            or not equivalent(after.get("content"),content) or names!=FUNCTIONS):
        raise ValueError("registry_verification_failed_review_tool_history")
    return {"status":"owui_tool_updated","version":version(content),"registered_functions":len(names),
            "source_sha256":hashlib.sha256(after["content"].encode()).hexdigest(),"access_grants_preserved":True,
            "live_chat_test":"pending"}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=3000)
    parser.add_argument("--sync-community",action="store_true",help="also rotate Community pin (brief WebUI recreation)")
    args=parser.parse_args()
    if not 1<=args.port<=65535:
        parser.error("invalid loopback port")
    try:
        # Fail before prompting for credentials if the expected app is absent.
        if request(args.port,"/api/version").get("version")!="0.14.0":
            raise ValueError("unsupported_webui_version")
        # Do not silently strand ordinary users on a local Community deployment.
        from sync_owui_community_hash import SOCKET, ID_KEY, inspect, env_map, preflight, sync
        if args.sync_community or Path(SOCKET).is_socket():
            info=inspect("open-webui")
            if env_map(info["Config"]["Env"]).get(ID_KEY)=="tethys_search" or args.sync_community:
                if not args.sync_community:
                    raise ValueError("community_requires_sync_flag")
                preflight(info)
        token=getpass.getpass("Open WebUI token (Enter to sign in as admin): ")
        if not token:
            email=input("Open WebUI admin email: ")
            password=getpass.getpass("Open WebUI admin password: ")
            reply=request(args.port,"/api/v1/auths/signin",body={"email":email,"password":password})
            del password
            token=reply.get("token")
            if not isinstance(token,str) or not token:
                raise ValueError("authentication_failed")
        content,_=build()
        result=update(args.port,token,content,backup=backup_tool)
        if args.sync_community:
            result["community"]=sync(content,args.port)
        print(json.dumps(result,sort_keys=True))
    except (ValueError,TypeError,AttributeError,KeyError,StopIteration,SyntaxError,OSError,RuntimeError) as exc:
        # No auth payloads, private URLs, source code, or response bodies.
        msg=str(exc)
        code=msg if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z_]{1,80}",msg) else type(exc).__name__
        print(json.dumps({"status":"owui_tool_update_not_verified","error":code}))
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
