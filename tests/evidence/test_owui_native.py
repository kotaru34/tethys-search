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
    async def test_profile_validation_preserves_requested_profile(self):
        for role in ("private","tor"):
            r=await self.call("quick_lookup",profile=role,category="image",query="FreeBSD")
            self.assertEqual((r["status"],r["profile"]),("invalid_request",role))
        self.client.execute.assert_not_called()
    async def test_document_lookup_is_forwarded_with_profile(self):
        for role in ("private","tor"):
            self.client.execute.return_value={"status":"ok","profile":role,"evidence":[],"fetched_documents":1}
            await self.call("quick_lookup",profile=role,category="wiki",query="FreeBSD",fetch_top=1)
            self.assertEqual(self.client.execute.call_args.args[0]["fetch_top"],1)
            self.assertEqual(self.client.execute.call_args.args[0]["profile"],role)
    async def test_science_lookup_is_forwarded_with_profile(self):
        self.client.execute.return_value={"status":"ok","profile":"tor","evidence":[]}
        r=await self.call("quick_lookup",profile="tor",category="science",query="distributed storage")
        self.assertEqual(r["profile"],"tor")
        self.assertEqual(self.client.execute.call_args.args[0]["fetch_top"],0)
        self.assertEqual(self.client.execute.call_args.args[0]["category"],"science")
        self.assertEqual(self.client.execute.call_args.args[0]["profile"],"tor")
    async def test_native_media_and_packages_forward_selected_profile(self):
        for role in ("private","tor"):
            for category in ("image","video","packages"):
                self.client.execute.return_value={"status":"ok","profile":role,"results":[]}
                kw={"video_scope":"federated"} if category=="video" else {}
                r=await self.call("search",profile=role,category=category,query="mountain landscape",**kw)
                self.assertEqual(r["profile"],role)
                self.assertEqual(self.client.execute.call_args.args[0]["category"],category)
                self.assertEqual(self.client.execute.call_args.args[0]["profile"],role)
                if kw:
                    self.assertEqual(self.client.execute.call_args.args[0]["video_scope"],"federated")
        self.client.execute.reset_mock()
        r=await self.call("search",profile="private",category="onion",query="public library")
        self.assertEqual((r["status"],r["profile"]),("invalid_request","private"))
        self.client.execute.assert_not_called()
    async def test_obsolete_onion_and_wrong_profile(self):
        for role in ("standard","tor"):
            r=await self.call("fetch",profile=role,url="http://"+"a"*16+".onion/")
            self.assertEqual((r["error"],r["profile"]),("obsolete_onion_v2",role))
        r=await self.call("fetch",url="http://"+"a"*56+".onion/")
        self.assertEqual(r["error"],"onion_requires_tor")
        self.client.execute.assert_not_called()
    async def test_native_search_and_only_one_function(self):
        self.assertEqual([x for x in dir(self.tool) if not x.startswith("_") and callable(getattr(self.tool,x))],["search_web"])
        r=await self.call("search",query="FRRouting",category="tech")
        self.assertEqual(r["status"],"ok")
        self.assertEqual(self.client.execute.call_args.args[0]["max_results"],5)
        self.assertTrue(self.client.execute.call_args.kwargs["user"].startswith("user_"))
        self.assertNotIn("user",inspect.signature(self.tool.search_web).parameters)
    async def test_profile_pdf_blocked_before_attachment(self):
        self.assertEqual((await self.call("pdf",profile="private"))["status"],"blocked")
        self.client.execute.assert_not_called()
    async def test_profile_visual_url_and_attachment_forwarded(self):
        for role in ("private","tor"):
            self.client.execute.return_value={"status":"ok","profile":role,"matches":[]}
            r=await self.call("reverse_image",profile=role,mode="product",url="https://example.org/a.jpg")
            self.assertEqual(r["profile"],role)
            self.assertEqual(self.client.execute.call_args.args[0]["profile"],role)
            self.assertTrue(self.client.execute.call_args.kwargs["allow_upload"])
            with patch.object(self.mod,"_attachment",new=AsyncMock(return_value=(b"data","image/png",1))):
                r=await self.call("reverse_image",profile=role,mode="artwork")
            self.assertEqual(r["profile"],role)
            self.assertEqual(self.client.execute.call_args.kwargs["attachment"],b"data")
    async def test_reject_unrelated_fields(self):
        self.assertEqual((await self.call("pdf",url="file:///etc/passwd"))["status"],"invalid_request")
        self.client.execute.assert_not_called()
    async def test_inline_images_select_current_or_history(self):
        f=types.ModuleType("open_webui.models.files")
        f.Files=Mock()
        conf=types.ModuleType("open_webui.config")
        conf.UPLOAD_DIR=Path("/nonexistent")
        conf.STORAGE_PROVIDER="local"
        with patch.dict(sys.modules,{"open_webui.models.files":f,"open_webui.config":conf}):
            def msg(data):
                return {"role":"user","content":[{"type":"image_url","image_url":{"url":"data:image/png;base64,"+base64.b64encode(data).decode()}}]}
            r=await self.call("reverse_image",mode="product",__messages__=[msg(b"old"),msg(b"current")])
            self.assertEqual(r["status"],"ambiguous")
            self.assertEqual(r["attachments"],[
                {"index":1,"user_turns_ago":0,"image_in_turn":1},
                {"index":2,"user_turns_ago":1,"image_in_turn":1}])
            self.client.execute.assert_not_called()
            for index,expected in ((1,b"current"),(2,b"old")):
                r=await self.call("reverse_image",mode="product",__messages__=[msg(b"old"),msg(b"current")],attachment_index=index)
                self.assertEqual(r["status"],"ok")
                self.assertEqual(self.client.execute.call_args.kwargs["attachment"],expected)
                self.assertTrue(self.client.execute.call_args.kwargs["allow_upload"])
            r=await self.call("reverse_image",mode="product",__messages__=[msg(b"old"),{"role":"user","content":"new"}])
            self.assertEqual(r["status"],"ok")
            self.assertEqual(self.client.execute.call_args.kwargs["attachment"],b"old")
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

    async def test_native_attachment_arguments_and_precise_errors(self):
        with patch.object(self.mod,"_attachment",new=AsyncMock(return_value=(b"data","application/pdf",1))):
            r=await self.call("pdf",query="read this",category="standard",language="uk",mode="auto",max_chars=3000,max_results=5,fetch_top=0)
            self.assertEqual(r["status"],"ok")
            self.assertEqual(self.client.execute.call_args.args[0],{"operation":"pdf","profile":"standard"})
        with patch.object(self.mod,"_attachment",new=AsyncMock(return_value=(b"data","image/png",1))):
            r=await self.call("reverse_image",query="find this",category="image",mode="auto",max_chars=3000)
            self.assertEqual(r["status"],"ok")
            self.assertEqual(self.client.execute.call_args.args[0]["mode"],"visual_similarity")
        self.assertEqual((await self.call("pdf",url="file:///etc/passwd"))["error"],"unexpected_fields")
        self.assertEqual((await self.call("reverse_image",mode="documentation"))["error"],"invalid_visual_mode")
        r=json.loads(await self.tool.search_web("pdf",__metadata__={"chat_id":"chat"}))
        self.assertEqual(r["error"],"missing_user_context")
        r=json.loads(await self.tool.search_web("pdf",__user__={"id":"user"}))
        self.assertEqual(r["error"],"missing_chat_context")
        with patch.object(self.mod,"_attachment",new=AsyncMock(side_effect=ValueError("attachment_required"))):
            self.assertEqual((await self.call("pdf"))["error"],"attachment_required")

    async def test_current_message_files_and_local_image_reference(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"sample.pdf"
            p.write_bytes(b"%PDF-1.4")
            im=root/"sample.png"
            im.write_bytes(b"image-bytes")
            f=types.ModuleType("open_webui.models.files")
            f.Files=Mock()
            async def owned(fid,user):
                self.assertEqual(user,"user")
                if fid=="pdf":
                    return types.SimpleNamespace(path=str(p),meta={"content_type":"application/pdf"})
                if fid=="img":
                    return types.SimpleNamespace(path=str(im),meta={"content_type":"image/png"})
                return None
            f.Files.get_file_by_id_and_user_id=AsyncMock(side_effect=owned)
            conf=types.ModuleType("open_webui.config")
            conf.UPLOAD_DIR=root
            conf.STORAGE_PROVIDER="local"
            with patch.dict(sys.modules,{"open_webui.models.files":f,"open_webui.config":conf}):
                r=await self.call("pdf",__files__=[{"id":"old"}],__messages__=[
                    {"role":"user","files":[{"id":"old"}]},
                    {"role":"user","files":[{"type":"file","url":"/api/v1/files/pdf/content"}],"content":"read"}])
                self.assertEqual(r["status"],"ok")
                self.assertEqual(self.client.execute.call_args.kwargs["attachment"],p.read_bytes())
                f.Files.get_file_by_id_and_user_id.assert_awaited_once_with("pdf","user")
                r=await self.call("pdf",__files__=[{"id":"pdf"}],__messages__=[{"role":"user","files":[],"content":"new"}])
                self.assertEqual(r["error"],"attachment_required")
                r=await self.call("reverse_image",__messages__=[{"role":"user","content":[
                    {"type":"input_image","image_url":"/api/v1/files/img/content"}]}])
                self.assertEqual(r["status"],"ok")
                self.assertEqual(self.client.execute.call_args.kwargs["attachment"],im.read_bytes())
                inline="data:image/png;base64,"+base64.b64encode(im.read_bytes()).decode()
                r=await self.call("reverse_image",__messages__=[{"role":"user","files":[{"id":"img","type":"image"}],"content":[
                    {"type":"image_url","image_url":{"url":inline}}]}])
                self.assertEqual(r["status"],"ok")
                self.assertEqual(self.client.execute.call_args.kwargs["attachment"],im.read_bytes())
                r=await self.call("reverse_image",__messages__=[{"role":"user","files":[{"id":"img","type":"image"}],"content":[
                    {"type":"image_url","image_url":{"url":"data:image/png;base64,"+base64.b64encode(b"other").decode()}}]}])
                self.assertEqual(r["status"],"ambiguous")
                self.assertEqual(r["attachment_count"],2)
                r=await self.call("reverse_image",__messages__=[{"role":"user","files":[{"id":"foreign","type":"image"}],"content":"test"}])
                self.assertEqual(r["error"],"attachment_required")

    async def test_saved_user_turn_when_replayed_files_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"sample.pdf"
            p.write_bytes(b"%PDF-1.4")
            f=types.ModuleType("open_webui.models.files")
            f.Files=Mock()
            f.Files.get_file_by_id_and_user_id=AsyncMock(return_value=types.SimpleNamespace(path=str(p),meta={"content_type":"application/pdf"}))
            conf=types.ModuleType("open_webui.config")
            conf.UPLOAD_DIR=root
            conf.STORAGE_PROVIDER="local"
            chats=types.ModuleType("open_webui.models.chats")
            chats.Chats=Mock()
            chats.Chats.get_chat_by_id_and_user_id=AsyncMock(return_value=object())
            chats.Chats.get_message_by_id_and_message_id=AsyncMock(return_value={"role":"user","id":"current","files":[{"id":"pdf"}]})
            with patch.dict(sys.modules,{"open_webui.models.files":f,"open_webui.config":conf,"open_webui.models.chats":chats}):
                args={"__user__":{"id":"user"},"__metadata__":{"chat_id":"chat","user_message_id":"current"},
                      "__messages__":[{"role":"user","id":"current","content":"read"}]}
                r=json.loads(await self.tool.search_web("pdf",**args))
                self.assertEqual(r["status"],"ok")
                self.assertEqual(self.client.execute.call_args.kwargs["attachment"],p.read_bytes())
                chats.Chats.get_chat_by_id_and_user_id.assert_awaited_once_with("chat","user")
                chats.Chats.get_message_by_id_and_message_id.assert_awaited_once_with("chat","current")
                chats.Chats.get_chat_by_id_and_user_id.return_value=None
                chats.Chats.get_message_by_id_and_message_id.reset_mock()
                r=json.loads(await self.tool.search_web("pdf",**args))
                self.assertEqual(r["error"],"attachment_required")
                chats.Chats.get_message_by_id_and_message_id.assert_not_awaited()

    async def test_native_explicit_url_no_attachment_access_and_one_tool(self):
        with patch.object(self.mod,"_attachment",new=AsyncMock()) as attachment:
            r=await self.call("reverse_image",url="https://example.org/public.jpg",mode="artwork",__files__=[{"id":"other"}])
            self.assertEqual(r["status"],"ok")
            self.assertEqual(self.client.execute.call_args.args[0]["url"],"https://example.org/public.jpg")
            self.assertIsNone(self.client.execute.call_args.kwargs["attachment"])
            self.assertTrue(self.client.execute.call_args.kwargs["allow_upload"])
            attachment.assert_not_awaited()
        self.client.execute.reset_mock()
        r=await self.call("reverse_image",url="https://example.org/public.jpg",attachment_index=1)
        self.assertEqual(r["error"],"attachment_index")
        self.client.execute.assert_not_called()

    async def test_smoke_lookup_requires_attributed_passage(self):
        from c006_c007_owui_setup import smoke_source
        scope={}
        exec(compile(smoke_source(),"native_smoke_fixture","exec"),scope)
        accepted={"status":"ambiguous","evidence":[{"url":"https://example.org/ref","excerpt":"Attributed passage"}]}
        self.assertTrue(scope["lookup_smoke_ok"](accepted))
        for row in (accepted|{"evidence_quality":"leads_only"},accepted|{"evidence":[{"url":"https://example.org/ref"}]},
                    accepted|{"evidence":[{"url":"file:///local","excerpt":"text"}]},accepted|{"status":"blocked"}):
            self.assertFalse(scope["lookup_smoke_ok"](row))
