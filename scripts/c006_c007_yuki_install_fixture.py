#!/usr/bin/env python3
"""Actual unprivileged user imports in a disposable CI toolkit.
Network/provider calls simulated; no real service or credential used.
"""
import base64
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess as sp
import tempfile
from unittest.mock import patch
import c006_c007_yuki_install as installer
import c006_c007_yuki_setup as setup

def main():
    if os.geteuid()!=0 or os.environ.get("GITHUB_ACTIONS")!="true":
        raise RuntimeError("ci_only")
    user="tethys-yuki-fixture"
    with tempfile.TemporaryDirectory(prefix="yuki-fixture-") as tmp:
        parent=Path(tmp)
        parent.chmod(0o755)
        home=parent/"home"
        sp.run(["useradd","--create-home","--home-dir",str(home),"--shell","/usr/sbin/nologin",user],check=True)
        try:
            a=pwd.getpwnam(user)
            toolkit=home/"tethys-toolkit"
            toolkit.mkdir()
            os.chown(toolkit,a.pw_uid,a.pw_gid)
            (toolkit/"AGENTS.md").write_text("Fixture")
            original=b'{"tools":{"stickers":{"schema":"stickers/schema.json"}}}'
            (toolkit/"registry.json").write_bytes(original)
            stickers=toolkit/"stickers"
            stickers.mkdir()
            (stickers/"keep").write_text("unchanged")
            exp={"host":"10.0.0.1","source":"10.0.0.2","files":{k:base64.b64encode(v).decode() for k,v in
                    {"ca.pem":b"fake ca","model.secret":b"a"*40,"consent.secret":b"b"*40}.items()}}
            values=installer.parse(setup.bundle("a"*40,exp,user))
            def offline_smoke(user,stage,conf):
                p=sp.run(["runuser","-u",user,"--","/usr/bin/python3","-B",str(stage/"search.py"),"--schema"],
                         capture_output=True,timeout=10,check=True)
                assert json.loads(p.stdout)["function"]["name"]=="search_web"
                # Actual account must be able to read config; no output.
                sp.run(["runuser","-u",user,"--","/usr/bin/test","-r",str(conf/"model.secret")],check=True)
                return {"status":"ai_client_ready","checks":{"fixture_imports":True}}
            # Failure must not publish the package or secret directory.
            with patch.object(installer,"route"),patch.object(installer,"smoke",return_value={"status":"ai_client_smoke_failed"}):
                try:
                    installer.install(*values,{})
                except ValueError as exc:
                    assert str(exc)=="ai_client_smoke_failed"
                else:
                    raise AssertionError("failed smoke promoted")
            assert not (toolkit/"search").exists()
            conf=home/".config/tethys-search/q10-client"
            assert not conf.exists()
            with patch.object(installer,"route"),patch.object(installer,"smoke",side_effect=offline_smoke):
                receipt={}
                assert installer.install(*values,receipt)=="ai_client_ready"
                assert receipt["installed"]
                assert (toolkit/"registry.json").read_bytes()==original
                assert (stickers/"keep").read_text()=="unchanged"
                assert conf.stat().st_mode&0o777==0o700
                assert (conf/"model.secret").stat().st_mode&0o777==0o600
                assert (conf/"model.secret").stat().st_uid==a.pw_uid
                again={}
                assert installer.install(*values,again)=="ai_client_ready"
                assert again["already_installed"]
                # Different revision must not silently overwrite.
                try:
                    installer.install("b"*40,*values[1:],{})
                except ValueError as exc:
                    assert str(exc)=="existing_tool_requires_review"
                else:
                    raise AssertionError("unknown install overwritten")
            print(json.dumps({"status":"passed","scope":"real unprivileged import/install, failure cleanup, existing-tool preservation and idempotence; mock network"}))
        finally:
            sp.run(["userdel",user],check=True)

if __name__=="__main__":
    main()
