"""Run actual pinned independent Python parsers on local HTML only.
Run from the dedicated CI checkouts; never access a search endpoint."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
from unittest.mock import patch

root=Path(sys.argv[1])
sys.path.insert(0,str(root/"nv7"))
import googlesearch as nv
synthetic='<div class="ezO2md"><a href="/url?q=https://www.example.org/"><span class="CVA68e">Example</span></a><span class="FrIlee">Example description</span></div>'
modern=(root/"openserp/google/testdata/search_results.html").read_text()
captcha=(root/"openserp/google/testdata/search_captcha.html").read_text()
def nv_count(body):
    with patch.object(nv,"_req",return_value=SimpleNamespace(text=body)):
        rows=list(nv.search("fixture",num_results=1,advanced=True))
    return sum(bool(r.url.startswith(("http://","https://")) and r.title) for r in rows)

def archived_count(body):
    loader=importlib.machinery.SourceFileLoader("archived_googler",str(root/"googler/googler"))
    spec=importlib.util.spec_from_loader(loader.name,loader)
    mod=importlib.util.module_from_spec(spec)
    sys.modules[loader.name]=mod
    loader.exec_module(mod)
    return len(mod.GoogleParser(body).results)

def safe(fn,body):
    try:return {"status":"parsed","results":fn(body)}
    except Exception as e:return {"status":"parser_error","error_type":type(e).__name__}

with patch.object(socket.socket,"connect",side_effect=RuntimeError("network disabled")), \
     patch.object(socket,"create_connection",side_effect=RuntimeError("network disabled")):
    nv_positive=nv_count(synthetic)
    assert nv_positive==1,"positive synthetic fixture failed"
    nv_captcha=nv_count(captcha)
    assert nv_captcha==0,"challenge mistaken for results"
    print(json.dumps({"implementation":"googlesearch-python","synthetic":nv_positive,
                      "modern_fixture":safe(nv_count,modern),"captcha":nv_captcha},sort_keys=True))
    print(json.dumps({"implementation":"googler","modern_fixture":safe(archived_count,modern),
                      "captcha_fixture":safe(archived_count,captcha)},sort_keys=True))
