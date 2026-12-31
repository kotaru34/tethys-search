"""Exercise the actual generated native artifact without network or credentials."""
import asyncio
import base64
import tempfile
from unittest.mock import AsyncMock, Mock, patch
import inspect
import json
from pathlib import Path
import sys
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from build_owui_simple_tool import build

EXPECTED = {
    "search_web": ("query", "category", "profile"),
    "lookup": ("query", "profile"),
    "search_images": ("query", "profile"),
    "search_videos": ("query", "profile"),
    "read_webpage": ("url", "profile", "offset"),
    "read_pdf": ("attachment_index",),
    "reverse_image": ("kind", "profile", "url", "attachment_index", "fallback_query"),
}

class FakeTransport:
    def __init__(self):
        self.calls = []
    def search_web(self, user, chat, request):
        self.calls.append(dict(request))
        profile = request["profile"]
        op = request["operation"]
        base = {"status": "ok", "profile": profile, "budget": {"remaining": 99},
                "ranking": "shared_q10", "client_transport_ms": 56}
        if op == "fetch":
            return base | {"url": request["url"], "markdown": "Source content",
                           "next_offset": 12000, "truncated": True}
        if op == "quick_lookup":
            return base | {"evidence": [{"title":"Source", "url":"https://example.org",
                                         "excerpt":"An excerpt", "profile":profile,
                                         "internal_id":"hidden"}]}
        return base | {"results":[{"title":"Source", "url":"https://example.org",
                                   "snippet":"Useful context", "profile":profile,
                                   "image_url":"https://example.org/image.png",
                                   "engines":["fixture"], "internal_id":"hidden"}]}

class FakeConsent:
    def __init__(self):
        self.calls = []
    def add_attachment(self, user, chat, mime, data, **kw):
        self.calls.append(("add", kw.get("profile","standard")))
        return {"status":"ok","attachment_id":"fixture-id","profile":kw.get("profile","standard")}
    def grant_visual(self, user, chat, aid, mode, providers, crop, **kw):
        self.calls.append(("grant", kw.get("profile","standard")))
        return {"status":"ok","consent_id":"fixture-consent","profile":kw.get("profile","standard")}
    def remove_attachment(self, user, chat, aid, **kw):
        self.calls.append(("remove",kw.get("profile","standard")))
        return {"status":"ok","profile":kw.get("profile","standard")}

class SimpleNativeTests(unittest.TestCase):
    def setUp(self):
        code, record = build()
        self.assertEqual(json.loads(record)[0]["id"], "tethys_search")
        self.assertEqual(json.loads(record)[0]["content"], code)
        self.assertIn("version: 0.9.3", code)
        self.mod = types.ModuleType("test_simple_native")
        sys.modules[self.mod.__name__] = self.mod
        self.addCleanup(sys.modules.pop,self.mod.__name__,None)
        exec(compile(code, "<native>", "exec"), self.mod.__dict__)
        self.transport = FakeTransport()
        client = object.__new__(self.mod.SearchWeb)
        client.model = self.transport
        client.consent = FakeConsent()
        client.visual_cache = self.mod.VisualResultCache()
        self.client = client
        self.mod._native_client = lambda: client
        self.tool = self.mod.Tools()
        self.ctx = {"__user__":{"id":"fixture-user"},
                    "__metadata__":{"chat_id":"fixture-chat"}}
    def call(self, name, **args):
        return json.loads(asyncio.run(getattr(self.tool,name)(**args, **self.ctx)))
    def test_saved_history_after_compaction_and_deferred_schema_call(self):
        # Actual OWUI v0.14.0 shape: saved history contains sibling branches,
        # context sent to the tool can contain ONLY the final text turn.
        history={
            "first":{"role":"user","parentId":None,"files":[{"id":"older","type":"image"}]},
            "a":{"role":"assistant","parentId":"first"},
            "second":{"role":"user","parentId":"a","files":[{"id":"wanted","type":"image"}]},
            "b":{"role":"assistant","parentId":"second"},
            "current":{"role":"user","parentId":"b","content":"find the anime","files":[]},
            "sibling":{"role":"user","parentId":"a","files":[{"id":"wrong-branch","type":"image"}]},
        }
        chats=types.ModuleType("open_webui.models.chats")
        chats.Chats=Mock()
        chats.Chats.get_chat_by_id_and_user_id=AsyncMock(return_value=types.SimpleNamespace(
            chat={"history":{"messages":history,"currentId":"sibling"}}))
        files=types.ModuleType("open_webui.models.files")
        files.Files=Mock()
        config=types.ModuleType("open_webui.config")
        config.STORAGE_PROVIDER="local"
        self.ctx["__metadata__"]["user_message_id"]="current"
        self.ctx["__metadata__"]["files"]=[{"id":"unrelated-aggregate"}]
        compacted=[{"role":"user","content":"find the anime"}]
        self.client.model.search_web=lambda *a: {"status":"ok","profile":"standard","matches":[{"title":"fixture"}]}
        sent=[]
        old_add=self.client.consent.add_attachment
        def add(user,chat,mime,data,**kw):
            sent.append(data)
            return old_add(user,chat,mime,data,**kw)
        self.client.consent.add_attachment=add
        emitter=AsyncMock()
        with tempfile.TemporaryDirectory() as d:
            config.UPLOAD_DIR=Path(d)
            for fid in ("older","wanted"):
                (Path(d)/fid).write_bytes(fid.encode())
            async def owned(fid,user):
                self.assertEqual(user,"fixture-user")
                self.assertIn(fid,("older","wanted"))
                return types.SimpleNamespace(path=str(Path(d)/fid),filename=fid+".png",meta={"content_type":"image/png"})
            files.Files.get_file_by_id_and_user_id=AsyncMock(side_effect=owned)
            modules={"open_webui.models.chats":chats,"open_webui.models.files":files,"open_webui.config":config}
            with patch.dict(sys.modules,modules),patch.object(self.mod,"_read_local",wraps=self.mod._read_local) as read:
                row=self.call("reverse_image",kind="anime_scene",__messages__=compacted,__event_emitter__=emitter)
                self.assertEqual(row["status"],"ambiguous")
                self.assertEqual(row["attachments"],[
                    {"index":1,"user_turns_ago":1,"image_in_turn":1,"filename":"wanted.png"},
                    {"index":2,"user_turns_ago":2,"image_in_turn":1,"filename":"older.png"}])
                read.assert_not_called()
                self.assertEqual(sent,[])
                self.assertEqual(emitter.call_args.args[0]["data"]["description"],"Tethys Search: ambiguous")

                for index in (0,3):
                    row=self.call("reverse_image",kind="anime_scene",attachment_index=index,__messages__=compacted,__event_emitter__=emitter)
                    self.assertEqual((row["status"],row["error"]),("invalid_request","attachment_index"))
                    self.assertEqual(emitter.call_args.args[0]["data"]["description"],"Tethys Search: invalid_request")
                    if index==3:
                        self.assertEqual(row["attachment_count"],2)
                self.assertEqual(sent,[])
                read.assert_not_called()

                row=self.call("reverse_image",kind="anime_scene",attachment_index=2,__messages__=compacted,__event_emitter__=emitter)
                self.assertEqual(row["status"],"ok")
                self.assertEqual(sent,[b"older"])
                self.assertEqual(read.call_count,1)
                self.assertEqual(emitter.call_args.args[0]["data"]["description"],"Tethys Search: ok")
                self.assertEqual(self.client.consent.calls,[("add","standard"),("grant","standard"),("remove","standard")])

                # Exactly the reported case: one image in an earlier turn
                # and no attachment in the text request. No index is needed.
                history["first"]["files"]=[]
                row=self.call("reverse_image",kind="anime_scene",__messages__=compacted)
                self.assertEqual(row["status"],"ok")
                self.assertEqual(sent,[b"older",b"wanted"])

                # A non-owned chat must not fall back to caller-shaped messages.
                chats.Chats.get_chat_by_id_and_user_id.return_value=None
                files.Files.get_file_by_id_and_user_id.reset_mock()
                row=self.call("reverse_image",kind="anime_scene",__messages__=[{"role":"user","files":[{"id":"wanted"}]}])
                self.assertEqual((row["status"],row["error"]),("invalid_request","attachment_context"))
                files.Files.get_file_by_id_and_user_id.assert_not_awaited()
                self.assertEqual(sent,[b"older",b"wanted"])

    def test_large_replayed_history_keeps_newest_choices(self):
        files=types.ModuleType("open_webui.models.files")
        files.Files=Mock()
        config=types.ModuleType("open_webui.config")
        config.STORAGE_PROVIDER="local"
        config.UPLOAD_DIR=Path("/nonexistent")
        def image(i):
            return {"role":"user","content":[{"type":"image_url","image_url":{
                "url":"data:image/png;base64,"+base64.b64encode(str(i).encode()).decode()}}]}
        history=[image(i) for i in range(65)]+[{"role":"user","content":"find it"}]
        with patch.dict(sys.modules,{"open_webui.models.files":files,"open_webui.config":config}):
            row=self.call("reverse_image",kind="anime_scene",__messages__=history)
        self.assertEqual(row["status"],"ambiguous")
        self.assertEqual(row["attachment_count"],64)
        self.assertEqual(row["attachments"][0]["user_turns_ago"],1)
        self.assertTrue(row["older_attachments_omitted"])
        self.assertEqual(self.client.consent.calls,[])

    def test_surface_matches_owui_discovery(self):
        functions = {name: getattr(self.tool,name) for name in dir(self.tool)
                     if not name.startswith("_") and callable(getattr(self.tool,name))
                     and not inspect.isclass(getattr(self.tool,name))}
        self.assertEqual(set(functions), set(EXPECTED))
        for name, fn in functions.items():
            params = {k:v for k,v in inspect.signature(fn).parameters.items()
                      if not k.startswith("__")}
            self.assertEqual(tuple(params), EXPECTED[name])
            required = [k for k,v in params.items() if v.default is inspect.Parameter.empty]
            self.assertEqual(required, ["url"] if name=="read_webpage" else
                             ["query"] if name in ("search_web","lookup","search_images","search_videos") else [])
    def test_all_profiles_first_call_no_optional_protocol_fields(self):
        for profile in ("standard","private","tor"):
            for name,category in (("search_web","standard"),("search_images","image"),
                                  ("search_videos","video")):
                with self.subTest(profile=profile,tool=name):
                    n = len(self.transport.calls)
                    row = self.call(name,query="FreeBSD tutorial",profile=profile)
                    self.assertEqual(row["status"],"ok")
                    self.assertEqual(row["profile"],profile)
                    self.assertEqual(len(self.transport.calls), n+1)
                    self.assertEqual(self.transport.calls[-1],
                        {"operation":"search","profile":profile,"category":category,
                         "query":"FreeBSD tutorial","max_results":8})
                    self.assertNotIn("budget",row)
                    self.assertNotIn("ranking",row)
                    self.assertNotIn("engines",row["results"][0])
                    self.assertNotIn("internal_id",row["results"][0])
    def test_lookup_and_fetch(self):
        row = self.call("lookup",query="FreeBSD",profile="private")
        self.assertEqual(row["evidence"][0]["excerpt"],"An excerpt")
        row = self.call("read_webpage",url="https://example.org",profile="tor")
        self.assertEqual(row["markdown"],"Source content")
        self.assertEqual(row["next_offset"],12000)
        self.call("read_webpage",url="https://example.org",profile="tor",offset=12000)
        self.assertEqual(self.transport.calls[-1]["offset"],12000)
    def test_onion_not_downgraded(self):
        row = self.call("search_web",query="Tor Project",category="onion",profile="private")
        self.assertEqual(row["status"],"invalid_request")
        self.assertEqual(row["profile"],"private")
        self.assertEqual(self.transport.calls,[])
    def test_profile_mismatch_rejected(self):
        self.client.model.search_web = lambda *a: {"status":"ok","profile":"standard",
                                                     "results":[{"url":"https://example.org"}]}
        row = self.call("search_videos",query="FreeBSD",profile="private")
        self.assertEqual(row["status"],"unavailable")
        self.assertNotIn("https://example.org",json.dumps(row))
    def test_attachments_lifecycle_and_projection(self):
        async def attachment(*args):
            return b"fixture", "application/pdf", 1
        self.mod._attachment = attachment
        self.client.model.search_web = lambda *a: {"status":"ok","profile":"standard",
            "page_count":1,"pages":[{"page":1,"text":"Actual document","debug":"ignored"}]}
        pdf = self.call("read_pdf")
        self.assertEqual(pdf["pages"],[{"page":1,"text":"Actual document"}])
        self.assertEqual(self.client.consent.calls,[("add","standard"),("remove","standard")])
        async def image(*args):
            return b"fixture", "image/png", 1
        self.mod._attachment = image
        self.client.model.search_web = lambda *a: {"status":"ok","profile":"tor",
            "matches":[{"title":"Example","episode":2,"similarity":0.95,
                        "source_url":"https://example.org","raw":"ignored"}]}
        result=self.call("reverse_image",kind="anime_scene",profile="tor")
        self.assertEqual(result["matches"][0]["episode"],2)
        self.assertEqual(self.client.consent.calls[-3:],[("add","tor"),("grant","tor"),("remove","tor")])
        self.assertIn("not independently verified",result["note"])
    def test_partial_reference_and_noise_projection(self):
        raw={"status":"partial","profile":"standard","results":[],
             "video_page_references":[{"title":"Video","url":"https://example.org/video","raw":"ignore"}],
             "budget":{"remaining":3},"query":"duplicate","candidate_count":1000,
             "warnings":["provider unavailable"]}
        out=self.mod._simple_result(json.dumps(raw),"search","standard")
        self.assertEqual(out["status"],"partial")
        self.assertIn("not verified",out["references_note"])
        self.assertNotIn("candidate_count",out)
        self.assertNotIn("raw",out["video_page_references"][0])
        self.assertLess(len(json.dumps(out)),500)

if __name__ == "__main__":
    unittest.main()

