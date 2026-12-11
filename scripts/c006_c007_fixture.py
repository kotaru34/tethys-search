#!/usr/bin/env python3
"""Disposable CI-only real systemd fixture; never run as a deployment."""
import base64
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image,ImageDraw,ImageFont,PngImagePlugin

ROOT=Path(__file__).resolve().parents[1]

def run_worker(src,row):
    args=["systemd-run","--quiet","--collect","--wait","--pipe","--service-type=exec",
          "--setenv=PYTHONPATH="+str(src),"--setenv=PYTHONDONTWRITEBYTECODE=1"]
    props=["DynamicUser=yes","PrivateNetwork=yes","PrivateTmp=yes","PrivateDevices=yes",
           "ProtectSystem=strict","ProtectHome=yes","NoNewPrivileges=yes","ProtectKernelTunables=yes",
           "ProtectKernelModules=yes","ProtectControlGroups=yes","RestrictSUIDSGID=yes",
           "RestrictAddressFamilies=AF_UNIX AF_INET AF_NETLINK","MemoryMax=384M","MemorySwapMax=0",
           "CPUQuota=100%","TasksMax=24","RuntimeMaxSec=25","TimeoutStopSec=5",
           "LimitCORE=0","StandardError=null","UMask=0077",
           "InaccessiblePaths=-/run/docker.sock -/run/netns -/run/dbus -/run/user"]
    args+=["--property="+p for p in props]
    args+=["/usr/bin/python3","-m","tethys_evidence.worker"]
    p=subprocess.run(args,input=json.dumps(row).encode(),capture_output=True,timeout=40)
    if p.returncode:
        raise RuntimeError("offline systemd fixture failed (exit %d)"%p.returncode)
    return json.loads(p.stdout)

def main():
    if os.geteuid()!=0 or os.environ.get("GITHUB_ACTIONS")!="true":
        raise RuntimeError("disposable CI runner only")
    with tempfile.TemporaryDirectory(prefix="c006-fixture-",dir="/opt") as root:
        path=Path(root)
        path.chmod(0o755)
        src=path/"src"
        src.mkdir(mode=0o755)
        for package in ("tethys_search","tethys_evidence"):
            shutil.copytree(ROOT/"src"/package,src/package,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        image=io.BytesIO()
        Image.new("RGB",(32,24),"blue").save(image,"PNG")
        result=run_worker(src,{"operation":"sanitize_image","data_b64":base64.b64encode(image.getvalue()).decode()})
        assert result["status"]=="ok" and result["mime"]=="image/jpeg"
        result=run_worker(src,{"operation":"quick_lookup","query":"network routing","profile":"standard",
            "sources":[{"url":"https://example.com/","title":"Routing","text":"Network routing uses a forwarding table.","profile":"standard"}]})
        assert result["status"]=="ok" and len(result["evidence"])==1
        result=run_worker(src,{"operation":"sanitize_image","data_b64":"invalid!"})
        assert result=={"status":"rejected","error":"invalid_base64"}
        result=run_worker(src,{"operation":"quick_lookup","query":"routing","profile":"private",
            "sources":[{"url":"https://example.com/","text":"routing","profile":"standard"}]})
        assert result=={"status":"rejected","error":"source_profile_mismatch"}
        result=run_worker(src,{"operation":"reverse_upload","data_b64":"AAAA"})
        assert result=={"status":"rejected","error":"invalid_operation"}
        scan=Image.new("RGB",(800,300),"white")
        ImageDraw.Draw(scan).text((40,90),"TETHYS DOCUMENT TEST",fill="black",
            font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",48))
        pdf=io.BytesIO()
        scan.save(pdf,format="PDF")
        result=run_worker(src,{"operation":"pdf_text","data_b64":base64.b64encode(pdf.getvalue()).decode()})
        assert result["status"]=="ok" and result["ocr_performed"] is True, {k:result.get(k) for k in ("status","error","ocr_status")}
        assert any("TETHYS DOCUMENT TEST" in page["text"].upper() for page in result["pages"])
        # Exercise the new raster operation in the actual DynamicUser,
        # loopback-only transient worker, not only in-process Pillow.
        image=io.BytesIO()
        metadata=PngImagePlugin.PngInfo()
        metadata.add_text("comment","synthetic fixture metadata")
        Image.new("RGBA",(1200,600),(255,100,50,128)).save(image,format="PNG",pnginfo=metadata)
        result=run_worker(src,{"operation":"thumbnail_raster","data_b64":base64.b64encode(image.getvalue()).decode()})
        assert result["status"]=="ok" and result["mime"]=="image/jpeg"
        raw=base64.b64decode(result["data_b64"],validate=True)
        assert 1<=len(raw)<=65536 and b"synthetic fixture metadata" not in raw
        with Image.open(io.BytesIO(raw)) as im:
            assert im.size==(320,160) and im.mode=="RGB" and not im.getexif()
        bad=run_worker(src,{"operation":"thumbnail_raster","data_b64":base64.b64encode(b"not an image").decode()})
        assert bad["status"]=="rejected"
        print(json.dumps({"status":"passed","isolated_jobs":8,"thumbnail_raster":True,"thumbnail_invalid_denied":True,
                          "scope":"real dynamic UID and loopback-only worker; no provider request"}))
if __name__=="__main__":
    main()
