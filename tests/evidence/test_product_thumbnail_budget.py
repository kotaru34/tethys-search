import base64
import contextlib
import hashlib
import hmac
import io
import threading
import unittest
from urllib.parse import urlencode
from unittest.mock import Mock
from PIL import Image
from tethys_evidence.gateway_contract import Principal
from tethys_evidence.thumbnail_budget import ThumbnailBudget,PER_USER,GLOBAL,MAX_BYTES,MAX_ENTRIES
from tethys_evidence.worker import handle

SECRET="fixture"
def query(n=0):
    url="https://example.org/image"+str(n)+".png"
    return urlencode({"url":url,"h":hmac.new(SECRET.encode(),url.encode(),hashlib.sha256).hexdigest()})

class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.time=100.
        self.b=ThumbnailBudget(lambda:self.time)
        self.p=Principal("family1","chat1")
        raw=io.BytesIO()
        Image.new("RGB",(64,64),"red").save(raw,format="PNG")
        self.network=Mock(return_value={"status":"ok","mime":"image/png","data_b64":base64.b64encode(raw.getvalue()).decode(),"cache_ttl_seconds":30})
        self.reserve=Mock(side_effect=lambda:contextlib.nullcontext(True))
    def request(self,n=0,p=None):
        return self.b.request(p or self.p,query(n),SECRET,self.network,handle,self.reserve)
    def test_same_chat_cache_no_quota_or_worker_reentry(self):
        first=self.request()
        second=self.request()
        self.assertEqual(first["status"],"ok")
        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        self.assertEqual(first["data"],second["data"])
        self.assertEqual(self.network.call_count,1)
        self.assertEqual(self.reserve.call_count,1)
        self.assertEqual(len(self.b.calls),1)
        self.assertFalse(self.request(p=Principal("family1","chat2"))["cache_hit"])
        self.assertFalse(self.request(p=Principal("family2","chat1"))["cache_hit"])
        self.time+=30
        self.assertFalse(self.request()["cache_hit"])
    def test_no_freshness_no_cache(self):
        self.network.return_value["cache_ttl_seconds"]=0
        self.assertFalse(self.request()["cache_hit"])
        self.assertFalse(self.request()["cache_hit"])
        self.assertEqual(self.b.bytes,0)
    def test_worker_busy_no_quota_or_network(self):
        self.reserve.side_effect=lambda:contextlib.nullcontext(False)
        self.assertEqual(self.request()["error"],"thumbnail_worker_busy")
        self.assertFalse(self.b.active)
        self.assertEqual(len(self.b.calls),0)
        self.network.assert_not_called()
    def test_per_user_and_global_quota_and_expiry(self):
        for i in range(PER_USER):
            self.assertEqual(self.request(i)["status"],"ok")
        self.assertEqual(self.request(100,p=Principal("family1","other"))["error"],"thumbnail_budget")
        self.assertTrue(self.request(0)["cache_hit"])
        for i in range(GLOBAL-PER_USER):
            self.assertEqual(self.request(i,p=Principal("family2","chat"))["status"],"ok")
        self.assertEqual(self.request(100,p=Principal("family3","chat"))["error"],"thumbnail_budget")
        self.time+=60
        self.assertEqual(self.request(100)["status"],"ok")
        self.assertLessEqual(self.b.bytes,MAX_BYTES)
        self.assertLessEqual(len(self.b.entries),MAX_ENTRIES)
    def test_parallel_miss_refused_without_queue(self):
        entered=threading.Event()
        release=threading.Event()
        original=self.network.return_value
        def network(row):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("fixture_timeout")
            return original
        self.network.side_effect=network
        result=[]
        t=threading.Thread(target=lambda:result.append(self.request()))
        t.start()
        try:
            self.assertTrue(entered.wait(5))
            self.assertEqual(self.request(1)["error"],"thumbnail_busy")
            self.assertEqual(self.network.call_count,1)
        finally:
            release.set()
            t.join(5)
        self.assertEqual(result[0]["status"],"ok")
    def test_bad_signature_and_profile_never_reserve(self):
        self.assertEqual(self.b.request(self.p,query(), "wrong",self.network,handle,self.reserve)["status"],"blocked")
        self.assertEqual(self.request(p=Principal("family1","chat",("private",)))["status"],"blocked")
        self.reserve.assert_not_called()
    def test_reservation_exception_releases_busy_flag(self):
        self.reserve.side_effect=RuntimeError("fixture")
        self.assertEqual(self.request()["error"],"thumbnail_worker_failed")
        self.assertFalse(self.b.active)
        self.reserve.side_effect=lambda:contextlib.nullcontext(True)
        self.assertEqual(self.request()["status"],"ok")
