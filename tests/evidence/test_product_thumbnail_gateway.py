import base64
import hashlib
import hmac
import threading
import unittest
from urllib.parse import urlencode
from unittest.mock import Mock
from tethys_evidence.gateway_contract import Principal,AttachmentVault
from tethys_evidence.gateway_dispatch import Gateway

SECRET="fixture"
URL="https://example.org/p.png"
JPEG=b"\xff\xd8synthetic\xff\xd9"
def query(url=URL):
    return urlencode({"url":url,"h":hmac.new(SECRET.encode(),url.encode(),hashlib.sha256).hexdigest()})

class GatewayThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.now=100.
        self.p=Principal("family","session")
        self.ai=Principal("ai","chat")
        self.backend=Mock(return_value={"status":"ok","mime":"image/jpeg","data_b64":base64.b64encode(JPEG).decode(),"bytes":len(JPEG),"cache_ttl_seconds":30})
        self.g=Gateway(AttachmentVault(),self.backend,clock=lambda:self.now)
        self.search={"operation":"search","profile":"standard","query":"fixture","category":"standard","max_results":3}
    def render(self,url=URL):
        return self.g.render_thumbnail(self.p,query(url),SECRET)
    def test_internal_combined_backend_cache_and_separate_model_quota(self):
        first=self.render()
        self.assertEqual(first["data"],JPEG)
        self.assertFalse(first["cache_hit"])
        self.assertTrue(self.render()["cache_hit"])
        self.backend.assert_called_once_with({"operation":"thumbnail_live","profile":"standard","url":URL})
        self.assertEqual(len(self.g.global_times),0)
        self.assertEqual(len(self.g.thumbnail_budget.calls),1)
    def test_existing_model_lane_busy_miss_denied_cache_still_available(self):
        self.assertEqual(self.render()["status"],"ok")
        self.g.active.acquire()
        try:
            self.assertTrue(self.render()["cache_hit"])
            self.assertEqual(self.render("https://example.org/other.png")["error"],"thumbnail_worker_busy")
            self.assertTrue(self.g.active.locked())
        finally:
            self.g.active.release()
        self.assertEqual(self.backend.call_count,1)
        self.assertEqual(len(self.g.thumbnail_budget.calls),1)
    def test_model_does_not_enter_backend_during_thumbnail(self):
        entered=threading.Event()
        release=threading.Event()
        response=self.backend.return_value
        def backend(row):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("fixture_timeout")
            return response
        self.backend.side_effect=backend
        out=[]
        thread=threading.Thread(target=lambda:out.append(self.render()))
        thread.start()
        try:
            self.assertTrue(entered.wait(5))
            result=self.g.execute(self.search,self.ai)
            self.assertEqual(result["error"],"backend_busy")
            self.assertEqual(self.backend.call_count,1)
        finally:
            release.set()
            thread.join(5)
        self.assertEqual(out[0]["status"],"ok")
        self.assertFalse(self.g.active.locked())
    def test_malformed_and_review_required_reply_never_cached(self):
        for row in ({"status":"ok","mime":"image/jpeg","data_b64":"invalid","bytes":3},
                    {"status":"unavailable","error":"operator_review_required"},
                    {"status":"ok","mime":"image/jpeg","data_b64":base64.b64encode(JPEG).decode(),"bytes":999}):
            self.backend.return_value=row
            result=self.render()
            self.assertEqual(result["status"],"unavailable")
            self.assertNotIn("data",result)
            self.assertFalse(self.g.active.locked())
        self.assertEqual(self.g.thumbnail_budget.bytes,0)
