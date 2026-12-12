import base64
import hashlib
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from tethys_quality.profile_search import execute,compile_search,compile_lookup,root_request,ProviderNotConfigured
from tethys_quality.profile_engines import LEGACY,EXTRA_ENGINES,expanded_settings,configured_engines
from tethys_remote.profile_catalog import profile_category_allowed

def row(**kw):
    return {"operation":"search","profile":"private","category":"image","query":"mountain landscape"}|kw
def reply(*hits):
    return 200,"application/json",json.dumps({"results":list(hits),"unresponsive_engines":[]}).encode()
def hit(engine,url,title="Mountain landscape",**kw):
    return {"engine":engine,"url":url,"title":title,"content":"Mountain landscape",**kw}
def onion():
    key=bytes(range(32)); version=b"\x03"
    checksum=hashlib.sha3_256(b".onion checksum"+key+version).digest()[:2]
    return "http://"+base64.b32encode(key+checksum+version).decode().lower()+".onion/"
def legacy(profile):
    names=LEGACY+(("ahmia",) if profile=="tor" else ())
    return ("use_default_settings:\n  engines:\n    keep_only:\n"+"".join("      - "+x+"\n" for x in names)
            +"    remove:\n      - google\nengines:\n  - name: wikipedia\n    disabled: false\n\npreferences:\n  lock: []\n"
            +"\noutgoing:\n  retries: 0\n"+("  using_tor_proxy: true\n  proxies:\n    all://:\n      - socks5h://192.0.2.1:9050\n" if profile=="tor" else ""))
class MediaTests(unittest.TestCase):
    def test_image_metadata_and_invalid_reference(self):
        for role in ("private","tor"):
            request=Mock(return_value=reply(hit("bing images","https://example.org/a",img_src="https://example.org/i.png"),
                                            hit("bing images","https://example.org/b",img_src="http://127.0.0.1/x"),
                                            hit("bing","https://example.org/c")))
            out=execute(row(profile=role),request,admitted=(role,))
            self.assertEqual(len(out["results"]),1)
            self.assertEqual(out["results"][0]["image_url"],"https://example.org/i.png")
            self.assertEqual(out["results"][0]["profile"],role)
            request.assert_called_once()
    def test_independent_image_provider_partial_results(self):
        for role in ("private","tor"):
            data={"results":[hit("wikicommons.images","https://commons.wikimedia.org/wiki/File:Mountain.jpg",
                                 img_src="https://upload.wikimedia.org/wikipedia/commons/a/a1/Mountain.jpg")],
                  "unresponsive_engines":[["bing images","access denied"]]}
            request=Mock(return_value=(200,"application/json",json.dumps(data).encode()))
            out=execute(row(profile=role),request,admitted=(role,))
            self.assertEqual(out["status"],"partial")
            self.assertEqual(out["results"][0]["engines"],["wikicommons.images"])
            self.assertEqual(out["results"][0]["profile"],role)
            self.assertEqual(request.call_args.args[1]["engines"],"bing images,wikicommons.images")
            request.assert_called_once()
    def test_video_scope_and_provenance(self):
        for role in ("private","tor"):
            req=Mock(return_value=reply(hit("sepiasearch","https://example.org/watch/a",length="03:10"),
                                        hit("bing videos","https://example.org/watch/b")))
            out=execute(row(profile=role,category="video",video_scope="federated"),req,admitted=(role,))
            self.assertEqual(len(out["results"]),1)
            self.assertEqual(out["results"][0]["result_kind"],"indexed_video")
            self.assertFalse(out["results"][0]["playback_verified"])
            self.assertEqual(req.call_args.args[1]["engines"],"sepiasearch")
        with self.assertRaises(ValueError):
            compile_search(row(video_scope="youtube"))
    def test_onion_only_tor_and_valid_v3(self):
        url=onion()
        request=Mock(return_value=reply(hit("ahmia",url),hit("ahmia","https://example.org/"),
                                        hit("ahmia","http://"+("a"*56)+".onion/")))
        self.assertEqual(execute(row(category="onion"),request,admitted=("private",))["status"],"unsupported")
        request.assert_not_called()
        out=execute(row(profile="tor",category="onion"),request,admitted=("tor",))
        self.assertEqual([x["url"] for x in out["results"]],[url])
        self.assertEqual(out["results"][0]["profile"],"tor")
        self.assertEqual(request.call_args.args[1]["engines"],"ahmia")
    def test_package_lookup_and_media_not_lookup(self):
        self.assertEqual(compile_search(row(category="packages"))[-1]["engines"],"npm,crates.io,docker hub,packagist")
        self.assertTrue(profile_category_allowed("tor","quick_lookup","packages"))
        for category in ("image","video","onion"):
            with self.assertRaises(ValueError):
                compile_lookup(row(operation="quick_lookup",profile="tor",category=category))
    def test_config_render_and_unconfigured_pool(self):
        for role in ("private","tor"):
            original=legacy(role)
            candidate=expanded_settings(original,role)
            self.assertEqual(configured_engines(candidate),configured_engines(original)+EXTRA_ENGINES)
            self.assertEqual(candidate.split("\noutgoing:")[1],original.split("\noutgoing:")[1])
            self.assertEqual("ahmia" in configured_engines(candidate),role=="tor")
            with self.assertRaises(ValueError):
                expanded_settings(candidate,role)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); path=root/"private/settings"; path.mkdir(parents=True)
            (path/"settings.yml").write_text(legacy("private"))
            c=SimpleNamespace(c4rt=SimpleNamespace(STATE=root))
            connection=Mock()
            with patch("tethys_quality.profile_search.os.geteuid",return_value=0):
                with self.assertRaises(ProviderNotConfigured):
                    root_request(c,"private",compile_search(row(category="video"))[-1],connection=connection)
            connection.assert_not_called()
