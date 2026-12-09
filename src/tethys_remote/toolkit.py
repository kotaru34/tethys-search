"""CLI and compact live smoke for the existing AI-host toolkit."""
import argparse
import json
from pathlib import Path
import secrets
import sys
import time
from .search_web import SearchWeb,TOOL,error
from .harness import Attachment,Context,invoke
from .client import MAX_INPUT
from tethys_evidence.gateway_wire import unique_pairs,bad_constant

DEFAULT_CONFIG=Path.home()/".config/tethys-search/q10-client/config.json"

def read_limited(path,limit):
    with open(path,"rb") as f:
        data=f.read(limit+1)
    if not 1<=len(data)<=limit:
        raise ValueError("input_size")
    return data

def decode(raw):
    return json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=bad_constant)

def load_client(path):
    path=Path(path)
    config=decode(read_limited(path,8192))
    if not isinstance(config,dict) or not {"host","ca","model_secret"}<=set(config)<={"host","ca","model_secret","consent_secret"}:
        raise ValueError("invalid_config")
    for key in ("ca","model_secret","consent_secret"):
        if key in config:
            config[key]=str(path.parent/Path(config[key]))
    return SearchWeb.from_files(**config)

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


def smoke(client):
    """Fixed public queries and synthetic PDF, from actual client identity.
    Six model requests at most, plus attachment add/remove. No image upload.
    """
    context=Context("fixture-"+secrets.token_hex(8),"search-smoke")
    checks={}
    probes={}
    def run(label,args,ctx=context):
        start=time.monotonic()
        r=invoke(client,args,ctx)
        probes[label]={"status":r.get("status"),"elapsed_ms":round((time.monotonic()-start)*1000),
                       "results":len(r.get("results",[])),"page_references":len(r.get("video_page_references",[])),
                       "evidence":len(r.get("evidence",[]))}
        for key in ("error","language","ranking","page_count","attachment_cleanup"):
            if key in r:
                probes[label][key]=r[key]
        return r
    for p in ("private","tor"):
        r=run(p,{"operation":"search","query":"fixture","profile":p})
        checks[p+"_denied"]=r.get("status")=="blocked" and r.get("profile")==p
    r=run("visual_no_consent",{"operation":"reverse_image","mode":"product"},Context(context.user,context.chat,(Attachment("image/png",b"fixture"),)))
    checks["visual_requires_intent"]=r.get("status")=="blocked"
    r=run("tech",{"operation":"search","query":"FRRouting BGP configuration documentation","category":"tech","language":"en","max_results":5})
    checks["q10_tech"]=r.get("status") in ("ok","partial") and r.get("ranking")=="shared_q10" and r.get("language")=="en" and 1<=len(r.get("results",[]))<=5
    if not checks["q10_tech"]:
        return {"status":"ai_client_smoke_failed","checks":checks,"probes":probes}
    r=run("image",{"operation":"search","query":"Nalgene wide mouth water bottle","category":"image","max_results":3})
    checks["image_results"]=r.get("status") in ("ok","partial") and len(r.get("results",[]))>0
    r=run("video",{"operation":"search","query":"FRRouting BGP tutorial","category":"video","max_results":3})
    checks["video_results"]=r.get("status") in ("ok","partial") and bool(r.get("results") or r.get("video_page_references"))
    r=run("fetch",{"operation":"fetch","url":"https://www.rfc-editor.org/rfc/rfc2606.html","mode":"documentation","max_chars":3000})
    checks["fetch"]=r.get("status")=="ok" and bool(r.get("markdown"))
    r=run("lookup",{"operation":"quick_lookup","query":"FreeBSD","category":"wiki","language":"en","fetch_top":0,"max_chars":1200})
    checks["lookup"]=r.get("status") in ("ok","partial") and bool(r.get("evidence"))
    r=run("pdf",{"operation":"pdf"},Context(context.user,context.chat,(Attachment("application/pdf",pdf_fixture()),)))
    checks["pdf"]=r.get("status")=="ok" and r.get("page_count")==1 and r.get("attachment_cleanup")!="ttl_pending"
    core=all(v for k,v in checks.items() if k not in ("image_results","video_results"))
    status="ai_client_smoke_failed" if not core else "ai_client_ready" if all(checks.values()) else "ai_client_ready_media_review"
    return {"status":status,"checks":checks,"probes":probes,
            "visual_provider_live_test":"not_requested_no_external_upload"}

def main():
    parser=argparse.ArgumentParser(description="Tethys Search toolkit: one JSON request on stdin")
    parser.add_argument("--config",type=Path,default=DEFAULT_CONFIG)
    parser.add_argument("--schema",action="store_true")
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--selftest",action="store_true")
    parser.add_argument("--user")
    parser.add_argument("--chat")
    parser.add_argument("--attachment",type=Path)
    parser.add_argument("--mime")
    parser.add_argument("--allow-upload",action="store_true")
    args=parser.parse_args()
    if args.schema:
        result=TOOL
        code=0
    elif args.selftest:
        result={"status":"ok","tool":TOOL["function"]["name"],"operations":TOOL["function"]["parameters"]["properties"]["operation"]["enum"]}
        code=0
    else:
        try:
            client=load_client(args.config)
            if args.smoke:
                result=smoke(client)
                code=0 if result["status"].startswith("ai_client_ready") else 1
            else:
                raw=sys.stdin.buffer.read(65537)
                if len(raw)>65536:
                    raise ValueError("request_budget")
                request=decode(raw)
                attachments=()
                if args.attachment:
                    attachments=(Attachment(args.mime,read_limited(args.attachment,MAX_INPUT)),)
                elif args.mime:
                    raise ValueError("missing_attachment")
                if not args.user or not args.chat:
                    raise ValueError("context_required")
                result=invoke(client,request,Context(args.user,args.chat,attachments,args.allow_upload))
                # Tool-level statuses are normal structured responses, not
                # a process crash. No automatic retry.
                code=0
        except (OSError,ValueError,TypeError,KeyError,RecursionError):
            result=error("client_configuration_or_input")
            code=1
    print(json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(",",":")),flush=True)
    return code
