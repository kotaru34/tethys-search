#!/usr/bin/env python3
"""Real Unix peer-credential fixture; no persistent listeners or accounts.
--ci uses a deterministic mock backend. --guest uses the reviewed C005/C006
operator and fixed public text probes only (no external image uploads).
"""
import argparse
import base64
import json
import os
from pathlib import Path
import pwd
import signal
import socket
import subprocess as sp
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from tethys_evidence.gateway_backend import OperatorBackend,validate_backend
from tethys_evidence.gateway_dispatch import MAX_RESPONSE
from tethys_evidence.gateway_local import LocalGateway,LocalClient,serve
from tethys_evidence.gateway_wire import exchange,peer_uid,receive

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def available_uids():
    used={p.pw_uid for p in pwd.getpwall()}
    # Do not impersonate an installed account or an existing process UID.
    for p in Path("/proc").glob("[0-9]*/status"):
        try:
            for line in p.read_text().splitlines():
                if line.startswith("Uid:"):
                    used.update(map(int,line.split()[1:]))
                    break
        except (OSError,ValueError):
            continue
    chosen=[i for i in range(60000,61000) if i not in used][:4]
    require(len(chosen)==4,"fixture_uid_capacity")
    return chosen

def drop(uid):
    os.setgroups([])
    os.setgid(uid)
    os.setuid(uid)
    require(os.geteuid()==uid and os.getegid()==uid,"fixture_uid")

def listener(path):
    s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    s.bind(path)
    # Ephemeral test only: allow unknown peers to reach SO_PEERCRED gate.
    # Production sockets use 0660 and dedicated groups.
    os.chmod(path,0o666)
    s.listen(4)
    return s

def fork_service(fn,close_socket,uid=None):
    pid=os.fork()
    if pid==0:
        try:
            close_socket.close()
            if uid is not None:
                drop(uid)
            fn()
        except BaseException:
            os._exit(1)
        os._exit(0)
    return pid

def call_as(uid,fn):
    r,w=os.pipe()
    pid=os.fork()
    if pid==0:
        os.close(r)
        try:
            drop(uid)
            result=fn()
            data=json.dumps(result,ensure_ascii=True,allow_nan=False).encode("ascii")
            require(len(data)<=MAX_RESPONSE,"fixture_reply_budget")
            with os.fdopen(w,"wb") as out:
                out.write(data)
            os._exit(0)
        except BaseException:
            os._exit(1)
    os.close(w)
    try:
        with os.fdopen(r,"rb") as f:
            raw=f.read(MAX_RESPONSE+1)
        _,status=os.waitpid(pid,0)
        require(status==0 and 1<=len(raw)<=MAX_RESPONSE,"fixture_client_failed")
        return json.loads(raw)
    finally:
        # waitpid above normally reaps; no extra signal to recycled PID.
        try:
            os.waitpid(pid,0)
        except ChildProcessError:
            pass

def stop_service(pid):
    try:
        os.kill(pid,signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        os.waitpid(pid,0)
    except ChildProcessError:
        pass

def denied_peer(path):
    # The server rejects before reading; do not race the server's close by
    # sending a request. Verify the actual peer and bounded rejection frame.
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(3)
        conn.connect(path)
        require(peer_uid(conn)==0,"fixture_server_uid")
        return receive(conn,MAX_RESPONSE,3)

def mock_backend(row):
    validate_backend(row)
    op=row["operation"]
    if op=="search_live":
        return {"status":"ok","profile":"standard","category":row["category"],"results":[
            {"url":"https://example.com/","title":"Fixture"}]}
    if op=="visual_search":
        return {"status":"partial","matches":[{"title":"Fixture bottle","identity_verified":False}],
                "data_b64":"must_not_escape"}
    if op=="pdf_text":
        return {"status":"ok","pages":[],"page_count":1}
    return {"status":"ok","profile":"standard"}

def verify_c005():
    p=sp.run(["/usr/bin/python3","-B","/opt/tethys-search/scripts/c005.py","verify"],
             capture_output=True,timeout=45)
    try:
        return p.returncode==0 and json.loads(p.stdout).get("status")=="local_fetch_ready_external_gates_pending"
    except (ValueError,TypeError):
        return False

def run(mode,revision):
    gateway_uid,model_uid,consent_uid,unknown_uid=available_uids()
    backend=mock_backend if mode=="ci" else OperatorBackend(revision)
    checks={}
    probes={}
    with tempfile.TemporaryDirectory(prefix="c008-fixture-",dir="/run") as tmp:
        os.chmod(tmp,0o711)
        gw_path=tmp+"/gateway.sock"
        be_path=tmp+"/backend.sock"
        gws=listener(gw_path)
        bes=listener(be_path)
        pids=[]
        try:
            pids.append(fork_service(lambda:serve(bes,{gateway_uid:"gateway"},lambda _,row:backend(row)),gws))
            def gateway_main():
                g=LocalGateway(lambda row:exchange(be_path,row,expected_uid=0,wait=350))
                serve(gws,{model_uid:"model",consent_uid:"consent"},g.handle,
                      reply_limit=MAX_RESPONSE,prune=g.prune)
            pids.append(fork_service(gateway_main,bes,gateway_uid))
        finally:
            gws.close()
            bes.close()
        client=LocalClient(gw_path)
        def model(row,user="fixture_user",chat="fixture_chat"):
            return call_as(model_uid,lambda:client.search_web(user,chat,row))
        def consent(action,req,user="fixture_user",chat="fixture_chat"):
            return call_as(consent_uid,lambda:client.request(user,chat,action,req))
        try:
            query={"operation":"search","profile":"standard","query":"FreeBSD documentation","category":"standard","max_results":5}
            checks["unknown_peer_denied"]=call_as(unknown_uid,lambda:denied_peer(gw_path))["error"]=="peer_denied"
            checks["model_direct_backend_denied"]=call_as(model_uid,lambda:denied_peer(be_path))["error"]=="peer_denied"
            checks["consent_direct_backend_denied"]=call_as(consent_uid,lambda:denied_peer(be_path))["error"]=="peer_denied"
            checks["model_cannot_grant"]=call_as(model_uid,lambda:client.request("fixture_user","fixture_chat","attachment_grant",{}))["status"]=="blocked"
            checks["consent_cannot_execute"]=consent("execute",query)["status"]=="blocked"
            checks["private_not_downgraded"]=model(query|{"profile":"private"})["status"]=="blocked"
            checks["tor_not_downgraded"]=model(query|{"profile":"tor"})["status"]=="blocked"
            checks["bang_denied"]=model(query|{"query":"!google FreeBSD"})["status"]=="invalid_request"
            # Dummy attachment stays inside gateway on guest. Only CI fake backend
            # receives its bytes, so this test never uploads a real photograph.
            a=consent("attachment_add",{"profile":"standard","mime":"image/jpeg","data_b64":"YWJj"})["attachment_id"]
            grant={"profile":"standard","attachment_id":a,"mode":"product","providers":["yandex_cbir"]}
            c=consent("attachment_grant",grant)["consent_id"]
            row=grant|{"operation":"reverse_image","consent_id":c}
            checks["cross_chat_denied"]=model(row,chat="other_chat")["status"]=="invalid_request"
            if mode=="ci":
                result=model(row)
                checks["consent_one_use"]=result["status"]=="partial" and model(row)["status"]=="invalid_request"
                checks["payload_not_projected"]="data_b64" not in result and result["result_kind"]=="visual_references"
            else:
                checks["unapproved_provider_denied"]=model(row|{"providers":["bing_visual"]})["status"]=="unsupported"
            checks["remove_attachment"]=consent("attachment_remove",{"profile":"standard","attachment_id":a})["status"]=="ok"
            checks["removed_attachment_denied"]=model(row,user="fixture_user",chat="fixture_chat")["status"]=="invalid_request"
            if not all(checks.values()):
                return checks,probes
            if mode=="ci":
                checks["search_through_both_sockets"]=model(query,user="fixture_search")["status"]=="ok"
                pdf=b"%PDF-fixture"
            else:
                from c006_c007_smoke import pdf_fixture
                pdf=pdf_fixture()
            a=consent("attachment_add",{"profile":"standard","mime":"application/pdf","data_b64":base64.b64encode(pdf).decode("ascii")},user="fixture_pdf")["attachment_id"]
            row={"operation":"pdf","profile":"standard","attachment_id":a}
            checks["pdf_other_chat_denied"]=model(row,user="fixture_pdf",chat="other_chat")["status"]=="invalid_request"
            start=time.monotonic()
            result=model(row,user="fixture_pdf")
            probes["pdf"]={"status":result.get("status"),"page_count":result.get("page_count"),
                           "elapsed_ms":round((time.monotonic()-start)*1000)}
            checks["pdf_through_both_sockets"]=result.get("status")=="ok" and result.get("page_count")==1
            checks["pdf_removed"]=consent("attachment_remove",{"profile":"standard","attachment_id":a},user="fixture_pdf")["status"]=="ok"
            if mode=="guest":
                cases=[("standard",query),
                    ("wiki",query|{"category":"wiki","query":"FreeBSD"}),
                    ("git",query|{"category":"git","query":"FreeBSD src"}),
                    ("tech",query|{"category":"tech","query":"BGP routing Linux"}),
                    ("image",query|{"category":"image","query":"Nalgene water bottle"}),
                    ("video",query|{"category":"video","query":"FreeBSD installation"}),
                    ("market",query|{"query":"water bottle Tritan","market":"amazon_de"}),
                    ("lookup",{"operation":"quick_lookup","profile":"standard","query":"FreeBSD","category":"wiki","fetch_top":0,"max_chars":1000}),
                    ("fetch",{"operation":"fetch","profile":"standard","url":"https://www.rfc-editor.org/rfc/rfc2606.html","mode":"documentation","max_chars":3000})]
                for name,args in cases:
                    start=time.monotonic()
                    result=model(args,user="fixture_"+name)
                    probes[name]={"status":result.get("status"),"elapsed_ms":round((time.monotonic()-start)*1000),
                                  "results":len(result.get("results",[])),"evidence":len(result.get("evidence",[])),
                                  "markdown_chars":len(result.get("markdown",""))}
                    if "error" in result:
                        probes[name]["error"]=result["error"]
        finally:
            for pid in reversed(pids):
                stop_service(pid)
    return checks,probes

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--ci",action="store_true")
    parser.add_argument("--guest",action="store_true")
    args=parser.parse_args()
    require(os.geteuid()==0 and args.ci!=args.guest,"explicit_root_fixture_mode")
    if args.ci:
        require(os.environ.get("GITHUB_ACTIONS")=="true","disposable_ci_only")
        revision="ci"
    else:
        require(ROOT==Path("/opt/tethys-search-evidence"),"operator_checkout_required")
        import c006_c007 as operator
        operator.preflight()
        revision=operator.git(ROOT,"rev-parse","HEAD")
        require(verify_c005(),"c005_before")
    checks,probes={},{}
    try:
        checks,probes=run("ci" if args.ci else "guest",revision)
    except Exception:
        checks["fixture_runtime"]=False
    finally:
        if args.guest:
            try:
                checks["c005_after"]=verify_c005()
            except (OSError,sp.SubprocessError):
                checks["c005_after"]=False
    if args.guest:
        checks["c005_before"]=True
        wanted=("standard","wiki","git","tech","image","video","market","lookup","fetch")
        probe_checks={}
        for name in wanted:
            p=probes.get(name,{})
            field="evidence" if name=="lookup" else "markdown_chars" if name=="fetch" else "results"
            probe_checks[name]=p.get("status") in ("ok","partial") and p.get(field,0)>0
        status=("guest_local_ipc_text_probes_passed" if all(probe_checks.values()) else "guest_local_ipc_passed_live_categories_pending") if all(checks.values()) else "fixture_failed"
    else:
        probe_checks={}
        status="fixture_passed" if all(checks.values()) else "fixture_failed"
    result={"checkpoint":"C008-local-ipc","revision":revision,"checks":checks,"probes":probes,"probe_checks":probe_checks,
            "status":status,"scope":"mock backend" if args.ci else "guest public text probes; no remote transport or image upload"}
    print(json.dumps(result,sort_keys=True),flush=True)
    return 0 if all(checks.values()) else 1

if __name__=="__main__":
    sys.exit(main())
