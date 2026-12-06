#!/usr/bin/env python3
"""Operator-only AI-host smoke. No credentials in argv, results or logs.
Run from the actual authorized AI network namespace, not Search VM.
No external image upload. All data is fixed public/synthetic.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tethys_remote.client import RemoteClient

def read_secret(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)!=0o600 or not 1<=st.st_size<=128:
            raise ValueError("credential_file_permissions")
        return f.read(129).decode("ascii").strip()

def pdf_fixture():
    # A small deterministic PDF 1.4 with valid xref offsets, no dependency
    # on pypdf on the AI host. Contains only synthetic public text.
    stream=b"BT /F1 12 Tf 20 100 Td (Tethys remote fixture) Tj ET\n"
    objs=[b"<< /Type /Catalog /Pages 2 0 R >>",
          b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
          b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
          b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
          b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"endstream"]
    data=bytearray(b"%PDF-1.4\n")
    offsets=[0]
    for i,body in enumerate(objs,1):
        offsets.append(len(data))
        data.extend(str(i).encode()+b" 0 obj\n"+body+b"\nendobj\n")
    xref=len(data)
    data.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(("%010d 00000 n \n"%offset).encode())
    data.extend(("trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"%xref).encode())
    return bytes(data)

def run(host,ca,model_secret,consent_secret):
    model=RemoteClient(host,ca,"model",model_secret)
    consent=RemoteClient(host,ca,"consent",consent_secret)
    wrong_model=RemoteClient(host,ca,"model",consent_secret)
    wrong_consent=RemoteClient(host,ca,"consent",model_secret)
    checks={}
    probes={}
    user="ai_probe_"+secrets.token_hex(8)
    chat="fixture"
    q={"operation":"search","profile":"standard","category":"standard","query":"FreeBSD documentation","max_results":3}
    last=0.0
    def call(fn,*args):
        nonlocal last
        delay=5.1-(time.monotonic()-last)
        if delay>0:
            time.sleep(delay)
        last=time.monotonic()
        result=fn(*args)
        return result,round((time.monotonic()-last)*1000)
    r,_=call(wrong_model.search_web,user,chat,q)
    checks["consent_password_not_model"]=r.get("http_status")==401
    r,_=call(wrong_consent.remove_attachment,user,chat,"img_fixture")
    checks["model_password_not_consent"]=r.get("http_status")==401
    if not all(checks.values()):
        return checks,probes
    r,_=call(model.search_web,user,chat,q|{"profile":"private"})
    checks["private_denied"]=r.get("status")=="blocked" and r.get("profile")=="private"
    r,_=call(model.search_web,user,chat,q|{"profile":"tor"})
    checks["tor_denied"]=r.get("status")=="blocked" and r.get("profile")=="tor"
    r,ms=call(model.search_web,user,chat,q)
    checks["search_transport"]=r.get("status") in ("ok","partial","no_results","insufficient") or (r.get("status")=="unavailable" and r.get("error")=="backend_unavailable")
    probes["search"]={"status":r.get("status"),"results":len(r.get("results",[])),"elapsed_ms":ms}
    r,_=call(consent.add_attachment,user,chat,"application/pdf",pdf_fixture())
    checks["attachment_added"]=r.get("status")=="ok" and isinstance(r.get("attachment_id"),str)
    if not checks["attachment_added"]:
        return checks,probes
    aid=r["attachment_id"]
    req={"operation":"pdf","profile":"standard","attachment_id":aid}
    try:
        r,_=call(model.search_web,user,"other",req)
        checks["cross_chat_denied"]=r.get("status")=="invalid_request"
        r,ms=call(model.search_web,user,chat,req)
        checks["pdf_roundtrip"]=r.get("status")=="ok" and r.get("page_count")==1
        probes["pdf"]={"status":r.get("status"),"page_count":r.get("page_count"),"elapsed_ms":ms}
    finally:
        r,_=call(consent.remove_attachment,user,chat,aid)
        checks["attachment_removed"]=r.get("status")=="ok"
    return checks,probes

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--host",required=True)
    parser.add_argument("--ca",required=True,type=Path)
    parser.add_argument("--model-secret",required=True,type=Path)
    parser.add_argument("--consent-secret",required=True,type=Path)
    args=parser.parse_args()
    report={"checkpoint":"C008-ai-client","status":"ai_client_smoke_failed"}
    try:
        model=read_secret(args.model_secret)
        consent=read_secret(args.consent_secret)
        if model==consent:
            raise ValueError("role_credentials_must_differ")
        checks,probes=run(args.host,args.ca,model,consent)
        report.update(checks=checks,probes=probes,status="ai_client_transport_ready_application_binding_pending" if all(checks.values()) else "ai_client_smoke_failed")
    except Exception as exc:
        report["error_type"]=type(exc).__name__
        report["error"]="client_smoke_failed"
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"]=="ai_client_transport_ready_application_binding_pending" else 1

if __name__=="__main__":
    sys.exit(main())
