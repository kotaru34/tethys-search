import asyncio
import base64
import inspect
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock,AsyncMock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from build_owui_tool import build

class NativeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        code,raw=build()
        self.assertEqual(json.loads(raw)[0]["content"],code)
        mod=types.ModuleType("tethys_native_fixture")
        sys.modules[mod.__name__]=mod
        self.addCleanup(sys.modules.pop,mod.__name__,None)
        exec(compile(code,"native_fixture","exec"),mod.__dict__)
        self.mod=mod
        self.tool=mod.Tools()
        self.client=Mock()
        self.client.execute.return_value={"status":"ok","results":[]}
        self.patch=patch.object(mod,"_native_client",return_value=self.client)
        self.patch.start()
        self.addCleanup(self.patch.stop)
    async def call(self,op,**kw):
        raw=await self.tool.search_web(op,__user__={"id":"user"},__metadata__={"chat_id":"chat"},**kw)
        return json.loads(raw)
    async def test_native_search_and_only_one_function(self):
        self.assertEqual([x for x in dir(self.tool) if not x.startswith("_") and callable(getattr(self.tool,x))],["search_web"])
        r=await self.call("search",query="FRRouting",category="tech")
        self.assertEqual(r["status"],"ok")
        self.assertEqual(self.client.execute.call_args.args[0]["max_results"],5)
        self.assertTrue(self.client.execute.call_args.kwargs["user"].startswith("user_"))
        self.assertNotIn("user",inspect.signature(self.tool.search_web).parameters)
    async def test_profile_blocked_before_attachment(self):
        self.assertEqual((await self.call("reverse_image",profile="private",mode="product"))["status"],"blocked")
        self.client.execute.assert_not_called()
    async def test_reject_unrelated_fields(self):
        self.assertEqual((await self.call("pdf",url="file:///etc/passwd"))["status"],"invalid_request")
        self.client.execute.assert_not_called()
    async def test_inline_image_only_latest_user(self):
        f=types.ModuleType("open_webui.models.files")
        f.Files=Mock()
        conf=types.ModuleType("open_webui.config")
        conf.UPLOAD_DIR=Path("/nonexistent")
        conf.STORAGE_PROVIDER="local"
        with patch.dict(sys.modules,{"open_webui.models.files":f,"open_webui.config":conf}):
            def msg(data):
                return {"role":"user","content":[{"type":"image_url","image_url":{"url":"data:image/png;base64,"+base64.b64encode(data).decode()}}]}
            r=await self.call("reverse_image",mode="product",__messages__=[msg(b"old"),msg(b"current")])
            self.assertEqual(r["status"],"ok")
            self.assertEqual(self.client.execute.call_args.kwargs["attachment"],b"current")
            self.assertTrue(self.client.execute.call_args.kwargs["allow_upload"])
            r=await self.call("reverse_image",mode="product",__messages__=[msg(b"old"),{"role":"user","content":"new"}])
            self.assertEqual(r["status"],"invalid_request")
    async def test_owned_pdf_path_and_ambiguity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"test.pdf"
            p.write_bytes(b"%PDF-1.4")
            f=types.ModuleType("open_webui.models.files")
            f.Files=Mock()
            f.Files.get_file_by_id_and_user_id=AsyncMock(return_value=types.SimpleNamespace(path=str(p),meta={"content_type":"application/pdf"}))
            conf=types.ModuleType("open_webui.config")
            conf.UPLOAD_DIR=root
            conf.STORAGE_PROVIDER="local"
            with patch.dict(sys.modules,{"open_webui.models.files":f,"open_webui.config":conf}):
                r=await self.call("pdf",__files__=[{"id":"a","file":{"id":"a","path":"/etc/passwd"}}])
                self.assertEqual(r["status"],"ok")
                self.assertEqual(self.client.execute.call_args.kwargs["attachment"],b"%PDF-1.4")
                self.assertFalse(self.client.execute.call_args.kwargs["allow_upload"])
                f.Files.get_file_by_id_and_user_id.assert_awaited_once_with("a","user")
                r=await self.call("pdf",__files__=[{"id":"a"},{"id":"b"}])
                self.assertEqual(r["status"],"ambiguous")
                self.assertEqual(r["attachment_count"],2)
                with self.assertRaises((ValueError,OSError)):
                    self.mod._read_local("/etc/passwd",root)
    async def test_status_event_failure_does_not_break_search(self):
        em=AsyncMock(side_effect=RuntimeError("gone"))
        r=await self.call("search",query="a",__event_emitter__=em)
        self.assertEqual(r["status"],"ok")
        self.assertEqual(em.await_count,2)

    async def test_native_source_events_only_real_passage(self):
        self.client.execute.return_value={"status":"ok","results":[{"url":"https://docs.example.org/a","title":"A","snippet":"Real passage"},
            {"url":"javascript:evil","title":"Bad","snippet":"bad"},
            {"url":"https://docs.example.org/a","snippet":"duplicate"},
            {"url":"https://example.org/no-passage","title":"No excerpt"}]}
        emitter=AsyncMock()
        r=await self.call("search",query="a",__event_emitter__=emitter)
        self.assertEqual(r["status"],"ok")
        events=[x.args[0] for x in emitter.call_args_list if x.args[0]["type"]=="source"]
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["data"]["document"],["Real passage"])
        self.assertEqual(events[0]["data"]["metadata"][0]["url"],"https://docs.example.org/a")
    async def test_inline_remote_is_not_fetched(self):
        f=types.ModuleType("open_webui.models.files")
        f.Files=Mock()
        conf=types.ModuleType("open_webui.config")
        conf.UPLOAD_DIR=Path("/nonexistent")
        conf.STORAGE_PROVIDER="local"
        with patch.dict(sys.modules,{"open_webui.models.files":f,"open_webui.config":conf}):
            r=await self.call("reverse_image",mode="product",__messages__=[{"role":"user","content":[
                {"type":"image_url","image_url":{"url":"https://example.org/private.png"}}]}])
        self.assertEqual(r["status"],"invalid_request")
        self.client.execute.assert_not_called()
