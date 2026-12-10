#!/usr/bin/env python3
"""C006/C007 candidate guest smoke. Public fixtures only, no paid requests.
No receipt promotion; final external and gateway gates are still outstanding.
"""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time

ROOT=Path("/opt/tethys-search-evidence")
CLI=ROOT/"scripts/c006_c007.py"
C005=Path("/opt/tethys-search/scripts/c005.py")
TRACE_FIXTURE="https://images.plurk.com/32B15UXxymfSMwKGTObY5e.jpg"

def invoke(row,timeout=300):
    start=time.monotonic()
    try:
        p=sp.run([sys.executable,"-B",str(CLI)],input=json.dumps(row).encode(),
                 stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
        r=json.loads(p.stdout)
        if not isinstance(r,dict):
            raise ValueError()
    except (OSError,ValueError,sp.TimeoutExpired):
        r={"status":"unavailable","error":"operator_runtime"}
    return r,round((time.monotonic()-start)*1000)

def pdf_fixture():
    # Trusted generated fixture only; arbitrary PDFs are parsed in worker.
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
    writer=PdfWriter()
    page=writer.add_blank_page(width=200,height=200)
    font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),
                           NameObject("/BaseFont"):NameObject("/Helvetica")})
    page[NameObject("/Resources")]=DictionaryObject({
        NameObject("/Font"):DictionaryObject({NameObject("/F1"):writer._add_object(font)})})
    stream=DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 100 Td (Tethys offline PDF) Tj ET")
    page[NameObject("/Contents")]=writer._add_object(stream)
    b=io.BytesIO()
    writer.write(b)
    return b.getvalue()

def jpeg_fixture():
    from PIL import Image,ImageDraw
    b=io.BytesIO()
    image=Image.new("RGB",(64,48),"white")
    draw=ImageDraw.Draw(image)
    draw.rectangle((4,4,36,36),fill="blue")
    exif=Image.Exif()
    exif[0x010F]="fixture camera metadata"
    image.save(b,"JPEG",exif=exif)
    return b.getvalue()

def b64(data):
    return base64.b64encode(data).decode()

def verify_c005():
    p=sp.run([sys.executable,"-B",str(C005),"verify"],capture_output=True,timeout=40)
    try:
        r=json.loads(p.stdout)
        return p.returncode==0 and r.get("status")=="local_fetch_ready_external_gates_pending"
    except ValueError:
        return False

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--public-reverse",action="store_true",help="explicitly send upstream public demo image to trace.moe; probe TinEye URL engine")
    args=parser.parse_args()
    if os.geteuid()!=0 or Path(__file__).resolve()!=ROOT/"scripts/c006_c007_smoke.py":
        print('{"status":"unavailable","error":"operator_checkout_required"}')
        return 1
    checks={}
    probes={}
    report={"checkpoint":"C006-C007","status":"candidate_smoke_failed","checks":checks,"probes":probes,
            "revision":sp.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()}
    def record(name,row,predicate,timeout=300):
        r,ms=invoke(row,timeout)
        probe={k:r[k] for k in ("status","error","http_status","provider","search_sources","fetched_documents",
                                "unresponsive_engines","evidence_chars","page_count","attributed_matches","provider_error_classes") if k in r}
        if isinstance(r.get("matches"),list):
            probe["matches"]=len(r["matches"])
            scores=[x["similarity"] for x in r["matches"] if isinstance(x,dict) and type(x.get("similarity")) in (float,int)]
            if scores:
                probe["best_similarity"]=max(scores)
        probe["elapsed_ms"]=ms
        try:
            checks[name]=bool(predicate(r))
        except (ValueError,TypeError,KeyError,OSError):
            checks[name]=False
        probes[name]=probe
    checks["c005_before"]=verify_c005()
    if not checks["c005_before"]:
        print(json.dumps(report,sort_keys=True))
        return 1
    try:
        from PIL import Image
        import pypdf
        report["packages"]={name:sp.check_output(["dpkg-query","-W","-f=${Version}",name],text=True).strip()
                            for name in ("python3-pil","python3-pypdf")}
        def image_ok(r):
            if r.get("status")!="ok" or r.get("mime")!="image/jpeg":
                return False
            data=base64.b64decode(r["data_b64"],validate=True)
            with Image.open(io.BytesIO(data)) as im:
                return im.size==(64,48) and not im.getexif() and hashlib.sha256(data).hexdigest()==r["sha256"]
        record("image",{"operation":"sanitize_image","data_b64":b64(jpeg_fixture())},image_ok)
        record("pdf",{"operation":"pdf_text","data_b64":b64(pdf_fixture())},
               lambda r:r.get("status")=="ok" and r["pages"][0]["page"]==1 and
                        "Tethys offline PDF" in r["pages"][0]["text"] and not r["ocr_performed"])
        record("invalid_image",{"operation":"sanitize_image","data_b64":b64(b"bad image")},
               lambda r:r.get("status")=="rejected")
        record("profile_mismatch",{"operation":"quick_lookup","profile":"private","query":"network routing",
               "sources":[{"profile":"standard","url":"https://example.com/","text":"network routing"}]},
               lambda r:r.get("error")=="source_profile_mismatch")
        record("reverse_no_consent",{"operation":"reverse_image","profile":"standard","provider":"trace.moe",
               "consent":False,"data_b64":b64(b"invalid"),"api_key":None},
               lambda r:r.get("error")=="explicit_standard_provider_consent_required")
        record("reverse_private_denied",{"operation":"reverse_image","profile":"private","provider":"trace.moe",
               "consent":True,"data_b64":b64(b"invalid"),"api_key":None},
               lambda r:r.get("error")=="explicit_standard_provider_consent_required")
        record("lookup_offline",{"operation":"quick_lookup","profile":"standard","query":"network routing",
               "sources":[{"profile":"standard","url":"https://example.com/","text":"Network routing uses a forwarding table."}]},
               lambda r:r.get("status")=="ok" and r["evidence"][0]["query_coverage"]==1)
        record("lookup_live",{"operation":"quick_lookup_live","profile":"standard","query":"FreeBSD documentation",
               "fetch_top":2,"max_chars":2400},
               lambda r:r.get("status")=="ok" and r.get("search_sources",0)>0 and r.get("fetched_documents",0)>0 and
                        0<r.get("evidence_chars",0)<=2400)
        if args.public_reverse:
            record("trace_public",{"operation":"reverse_image","profile":"standard","provider":"trace.moe",
                   "consent":True,"url":TRACE_FIXTURE,"api_key":None},
                   lambda r:r.get("status")=="ok" and r.get("http_status")==200 and
                            any(x.get("similarity",0)>=0.8 for x in r.get("matches",[])))
            record("tineye_public_url",{"operation":"tineye_public_probe"},
                   lambda r:r.get("status")=="ok" and r.get("attributed_matches",0)>0)
    except (ImportError,OSError,ValueError,sp.SubprocessError) as exc:
        report["error_type"]=type(exc).__name__
        report["error"]="fixture_or_package_failure"
    finally:
        checks["c005_after"]=verify_c005()
    required={"image","pdf","invalid_image","profile_mismatch","reverse_no_consent","reverse_private_denied",
              "lookup_offline","lookup_live","c005_before","c005_after"}
    if all(checks.get(k) is True for k in required):
        report["status"]="candidate_core_ready_provider_gates_pending"
        if args.public_reverse and checks.get("trace_public") and checks.get("tineye_public_url"):
            report["status"]="candidate_public_probes_passed_production_gates_pending"
    report["not_verified"]=["production_dependency_lock","gateway_attachment_ownership","private_tor_payload_admission",
                            "tineye_paid_upload","free_general_attachment_reverse","parser_adversarial_resource_tests",
                            "external_router_and_reboot_gates"]
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if all(checks.get(k) is True for k in required) else 1

if __name__=="__main__":
    sys.exit(main())
