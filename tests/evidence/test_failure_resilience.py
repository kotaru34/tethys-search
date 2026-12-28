import json
import unittest
from unittest.mock import Mock, patch
from tethys_evidence.gateway_dispatch import Gateway, public_response
from tethys_evidence.gateway_contract import AttachmentVault, Principal
import test_simple_native

class DiagnosticsTests(unittest.TestCase):
    def test_merge_failure_reaches_public_response_without_raw_trace(self):
        for profile in ("standard","private","tor"):
            out=public_response("visual_search",{
                "profile":profile,"status":"unavailable","stage":"visual_providers",
                "providers":[{"provider":"google_lens","status":"unavailable",
                    "error":"provider_challenge","http_status":403,"http_trace":[{"url":"secret"}]}],
                "matches":[]},profile=profile)
            self.assertEqual(out["status"],"blocked")
            self.assertEqual(out["error"],"provider_blocked")
            self.assertEqual(out["providers"][0]["error"],"provider_challenge")
            self.assertNotIn("secret",json.dumps(out))
    def test_unknown_provider_error_not_public(self):
        out=public_response("visual_search",{"status":"unavailable","providers":[
            {"provider":"iqdb","status":"unavailable","error":"private raw data"}]})
        self.assertEqual(out["error"],"backend_unavailable")
        self.assertNotIn("private raw data",json.dumps(out))
    def test_single_retry_only_on_confirmed_pre_execution_busy(self):
        request={"operation":"search","profile":"standard","query":"example","category":"standard"}
        first={"status":"rate_limited","error":"c005_busy"}
        second={"status":"unavailable","error":"operator_review_required","fault_reason":"operator_timeout"}
        backend=Mock(side_effect=[first,second])
        gateway=Gateway(AttachmentVault(),backend,rate_limited=lambda _:False)
        with patch("tethys_evidence.gateway_dispatch.time.sleep"):
            out=gateway.execute(request,Principal("user","chat"))
        self.assertEqual(backend.call_count,2)
        self.assertEqual(out["error"],"operator_review_required")
    def test_no_retry_after_unknown_execution(self):
        backend=Mock(return_value={"status":"unavailable","error":"operator_review_required"})
        gateway=Gateway(AttachmentVault(),backend,rate_limited=lambda _:False)
        gateway.execute({"operation":"search","profile":"standard","query":"example","category":"standard"},Principal("user","chat"))
        self.assertEqual(backend.call_count,1)

class GuardTests(unittest.TestCase):
    def setUp(self):
        fixture=test_simple_native.SimpleNativeTests("test_surface_matches_owui_discovery")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.mod=fixture.mod
        self.client=Mock()
        self.client.execute.return_value={"status":"unavailable","profile":"tor","error":"provider_failed"}
    def execute(self, q="one",turn="turn",profile="tor",user="user",chat="chat",mode="artwork",image=b"a",fallback=None):
        return self.mod._guarded_execute(self.client,{"operation":"reverse_image","profile":profile,
            "mode":mode,"hint":q},user,chat,turn,image,"image/png",True,fallback)
    def test_failure_dedupe_and_scope(self):
        self.assertEqual(self.execute()["error"],"provider_failed")
        self.assertEqual(self.execute()["error"],"duplicate_failure")
        self.assertEqual(self.client.execute.call_count,1)
        self.execute(q="two",image=b"b")
        self.assertEqual(self.execute(q="three",image=b"c")["error"],"circuit_open")
        self.assertEqual(self.client.execute.call_count,2)
        self.execute(profile="private")
        self.execute(user="other")
        self.execute(mode="anime_scene")
        self.assertEqual(self.client.execute.call_count,5)
    def test_new_turn_and_expiry(self):
        with patch.object(self.mod.time,"monotonic",return_value=100):
            self.execute()
            self.execute(turn="next")
            self.assertEqual(self.execute(turn="third")["error"],"circuit_open")
        with patch.object(self.mod.time,"monotonic",return_value=131):
            self.execute(turn="third")
            self.assertEqual(self.client.execute.call_count,3)
    def test_no_retry_after_no_results_and_projection(self):
        self.client.execute.return_value={"status":"no_results","profile":"tor"}
        self.execute()
        row=self.execute()
        projected=self.mod._simple_result(json.dumps(row),"reverse_image","tor")
        self.assertEqual(projected["retry_disposition"],"suppressed")
        self.assertEqual(projected["failure_protocol"],"tethys-search-failure-v1")
        self.assertEqual(projected["previous_error"],"no_results")
        self.assertEqual(self.client.execute.call_count,1)

    def test_text_fallback_never_uploads_or_switches_profile(self):
        self.client.execute.side_effect=[
            {"status":"unavailable","profile":"tor","stage":"visual_providers","error":"provider_challenge"},
            {"status":"ok","profile":"tor","results":[{"title":"lead","url":"https://example.org"}]}]
        out=self.execute(q="known clue",fallback="known clue")
        self.assertEqual(out["fallback_status"],"ok")
        args,kw=self.client.execute.call_args
        self.assertEqual(args[0]["profile"],"tor")
        self.assertEqual(args[0]["operation"],"search")
        self.assertNotIn("attachment",kw)
        self.assertEqual(self.execute(q="another clue")["error"],"duplicate_failure")
        self.assertEqual(self.client.execute.call_count,2)

    def test_inflight_dedupe(self):
        import concurrent.futures
        import threading
        entered=threading.Event()
        release=threading.Event()
        def execute(*args,**kwargs):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("fixture timeout")
            return {"status":"unavailable","profile":"tor","error":"provider_failed"}
        self.client.execute.side_effect=execute
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(self.execute)
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.execute()["error"],"duplicate_inflight")
                self.assertEqual(self.client.execute.call_count,1)
            finally:
                release.set()
            self.assertEqual(future.result(timeout=2)["error"],"provider_failed")

    def test_native_shared_deadline_and_cleanup(self):
        def execute(*args,**kwargs):
            self.assertEqual(self.mod._CLIENT_DEADLINE.end,290)
            return {"status":"ok","profile":"tor"}
        self.client.execute.side_effect=execute
        with patch.object(self.mod.time,"monotonic",return_value=100):
            self.assertEqual(self.execute()["status"],"ok")
        self.assertFalse(hasattr(self.mod._CLIENT_DEADLINE,"end"))

    def test_backend_initialization_failure_is_suppressed(self):
        args={"operation":"reverse_image","profile":"tor","mode":"artwork"}
        with patch.object(self.mod,"_native_client",side_effect=OSError("fixture")) as init:
            first=self.mod._guarded_execute(None,args,"user","chat","turn",b"a","image/png",True)
            again=self.mod._guarded_execute(None,args,"user","chat","turn",b"a","image/png",True)
        self.assertEqual(first["error"],"tool_unavailable")
        self.assertEqual(again["error"],"duplicate_failure")
        self.assertEqual(init.call_count,1)
