import json
import unittest
from unittest.mock import Mock,patch
from tethys_remote.client import RequestPacer
from tethys_remote.search_web import SearchWeb,prepare,TOOL
from tethys_remote.harness import Attachment,Context,invoke,tool_message

class ClientTests(unittest.TestCase):
    def setUp(self):
        with patch("tethys_remote.search_web.RemoteClient") as ctor:
            self.model,self.consent=Mock(),Mock()
            ctor.side_effect=[self.model,self.consent]
            self.client=SearchWeb("10.0.0.1","ca","a","b")
            self.assertIs(ctor.call_args_list[0].kwargs["pacer"],ctor.call_args_list[1].kwargs["pacer"])
        self.model.search_web.return_value={"status":"ok","ranking":"shared_q10","results":[{"title":"A","url":"https://example.org/"}]}
        self.consent.add_attachment.return_value={"status":"ok","attachment_id":"img"}
        self.consent.grant_visual.return_value={"status":"ok","consent_id":"grant"}
        self.consent.remove_attachment.return_value={"status":"ok"}
    def test_visual_profile_propagates_through_consent_and_cleanup(self):
        for role in ("private","tor"):
            self.consent.add_attachment.return_value={"status":"ok","profile":role,"attachment_id":"img"}
            self.consent.grant_visual.return_value={"status":"ok","profile":role,"consent_id":"grant"}
            self.consent.remove_attachment.return_value={"status":"ok","profile":role}
            self.model.search_web.return_value={"status":"ok","profile":role,"matches":[{"title":"fixture"}]}
            r=self.client.execute({"operation":"reverse_image","profile":role,"mode":"duplicate"},user="u",chat="c",attachment=b"image",mime="image/png",allow_upload=True)
            self.assertEqual(r["profile"],role)
            for fn in (self.consent.add_attachment,self.consent.grant_visual,self.consent.remove_attachment):
                self.assertEqual(fn.call_args.kwargs["profile"],role)
            self.assertEqual(self.model.search_web.call_args.args[2]["profile"],role)
            self.consent.grant_url.return_value={"status":"ok","profile":role,"consent_id":"grant"}
            r=self.client.execute({"operation":"reverse_image","profile":role,"mode":"duplicate","url":"https://example.org/a.jpg"},user="u",chat="c",allow_upload=True)
            self.assertEqual(r["profile"],role)
            self.assertEqual(self.consent.grant_url.call_args.kwargs["profile"],role)
        self.model.search_web.return_value={"status":"ok","profile":"standard","matches":[{"title":"wrong"}]}
        r=self.client.execute({"operation":"reverse_image","profile":"tor","mode":"duplicate","url":"https://example.org/a.jpg"},user="u",chat="c",allow_upload=True)
        self.assertEqual(r,{"status":"unavailable","profile":"tor","error":"backend_profile_mismatch"})
    def test_exact_result_budget_and_no_double_rank(self):
        r=self.client.execute({"operation":"search","query":"A","max_results":1},user="u",chat="c")
        self.assertEqual(r["ranking"],"shared_q10")
        self.assertEqual(self.model.search_web.call_args.args[2]["max_results"],1)
    def test_quick_lookup_no_default_fetch(self):
        self.client.execute({"operation":"quick_lookup","query":"FreeBSD"},user="u",chat="c")
        self.assertEqual(self.model.search_web.call_args.args[2]["fetch_top"],0)
    def test_bad_crop_prevents_upload(self):
        for args in ({"mode":"anime_scene","crop":[0,0,1000,1000]},{"mode":"product","crop":[2,1,1,2]},
                     {"mode":"product","hint":3},{"mode":"product","max_results":True}):
            r=self.client.execute({"operation":"reverse_image",**args},user="u",chat="c",attachment=b"a",mime="image/png",allow_upload=True)
            self.assertEqual(r["status"],"invalid_request")
        self.consent.add_attachment.assert_not_called()
    def test_cleanup_failure_not_retry(self):
        self.consent.remove_attachment.return_value={"status":"rate_limited"}
        r=self.client.execute({"operation":"pdf"},user="u",chat="c",attachment=b"pdf",mime="application/pdf")
        self.assertEqual(r["attachment_cleanup"],"ttl_pending")
        self.consent.remove_attachment.assert_called_once()
    def test_untrusted_call_paths_rejected(self):
        ctx=Context("a@b","chat/one")
        for raw in ('{"operation":"search","query":"a","query":"b"}','{"operation":"pdf","attachment":"/etc/passwd"}'):
            msg=tool_message(self.client,{"id":"call-1","type":"function","function":{"name":"search_web","arguments":raw}},ctx)
            self.assertEqual(json.loads(msg["content"])["status"],"invalid_request")
            self.assertEqual(msg["tool_call_id"],"call-1")
        self.model.search_web.assert_not_called()
        self.consent.add_attachment.assert_not_called()
    def test_context_and_ambiguity(self):
        a=Attachment("image/png",b"x")
        ctx=Context("a@b","chat/one",(a,a),True)
        r=invoke(self.client,{"operation":"reverse_image","mode":"product"},ctx)
        self.assertEqual(r["status"],"ambiguous")
        self.consent.add_attachment.assert_not_called()
        self.assertEqual(ctx.ids()[0],Context("a@b","other").ids()[0])
        self.assertNotEqual(ctx.ids()[1],Context("a@b","other").ids()[1])
    def test_private_does_not_send_or_add_attachment(self):
        ctx=Context("u","c",(Attachment("application/pdf",b"pdf"),))
        r=invoke(self.client,{"operation":"pdf","profile":"private"},ctx)
        self.assertEqual(r["profile"],"private")
        self.assertEqual(r["status"],"blocked")
        self.consent.add_attachment.assert_not_called()

class PacerTests(unittest.TestCase):
    def test_small_burst_and_refill(self):
        now=[0.0]
        sleeps=[]
        def sleep(delay):
            sleeps.append(delay)
            now[0]+=delay
        p=RequestPacer(lambda:now[0],sleep)
        p.acquire()
        p.acquire()
        self.assertEqual(sleeps,[])
        p.acquire()
        self.assertAlmostEqual(sleeps[-1],5.1)
        now[0]+=20
        p.acquire()
        p.acquire()
        self.assertEqual(len(sleeps),1)
