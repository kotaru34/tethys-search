import unittest
from unittest.mock import Mock,patch
from html import escape
from tethys_evidence.lens import lens
from tethys_evidence.lens_consent import submission,Session
from tethys_search.fetch_policy import FetchError

URL="https://www.google.com/search?vsrid=fixture&udm=37"
CONSENT="https://consent.google.com/m?continue=fixture"
PAGE=b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="https://shop.example.org/item"><span class="Yt787">Bottle model</span></a></div>'
def form(url=URL,action="https://consent.google.com/save",label="Reject all"):
    return ('<form action="'+action+'" method="post"><input type="hidden" name="continue" value="'+escape(url,quote=True)+'"><input type="hidden" name="set_eom" value="true"><button>'+label+'</button></form>').encode()

class ConsentTests(unittest.TestCase):
    def test_real_form_only(self):
        data=submission(form(),CONSENT,URL)
        self.assertIn(b"set_eom=true",data)
        for raw in (form("https://evil.example/"),form(action="https://evil.example/save"),form(label="Accept all")):
            with self.assertRaises(FetchError):
                submission(raw,CONSENT,URL)
    def test_multiple_valid_reject_forms_select_first_unchanged(self):
        first=form().replace(b"set_eom",b"provider_field_a")
        second=form().replace(b"set_eom",b"provider_field_b")
        diag={}
        result=submission(form(label="Accept all")+first+second,CONSENT,URL,diag)
        self.assertEqual(result,submission(first,CONSENT,URL))
        self.assertNotIn(b"provider_field_b",result)
        self.assertEqual(diag["eligible_forms"],2)
        self.assertEqual(diag["outcome"],"selected_first_reject")

    def test_one_upload_one_consent_post(self):
        with patch("tethys_evidence.visual_transport.exchange",side_effect=[
            (303,URL,"",""),(302,CONSENT,"",""),(200,"","text/html",form()),
            (303,URL,"",""),(200,"","text/html",PAGE)]) as req:
            result=lens(Mock(),b"jpeg","product",[])
            self.assertEqual(result["status"],"ok")
            self.assertEqual([x.args[2] for x in req.call_args_list],["POST","GET","GET","POST","GET"])
            self.assertIn(b"encoded_image",req.call_args_list[0].args[3])
            self.assertNotIn(b"encoded_image",req.call_args_list[3].args[3])
            self.assertEqual(len({id(x.kwargs["session"]) for x in req.call_args_list}),1)
    def test_second_interstitial_stops(self):
        with patch("tethys_evidence.visual_transport.exchange",side_effect=[
            (303,URL,"",""),(302,CONSENT,"",""),(200,"","text/html",form()),
            (303,URL,"",""),(302,CONSENT,"","")]) as req:
            with self.assertRaises(FetchError):
                lens(Mock(),b"jpeg","product",[])
            self.assertEqual(req.call_count,5)
    def test_empty_cookie_jar(self):
        self.assertEqual(Session().headers(URL),{})

    def test_equivalent_continuation_and_irrelevant_form(self):
        from tethys_evidence.lens_consent import same_result
        expected="https://www.google.com/search?vsrid=fixture&udm=37&x=a%20b"
        reordered="https://www.google.com/search?x=a+b&udm=37&vsrid=fixture"
        self.assertTrue(same_result(expected,reordered))
        self.assertFalse(same_result(expected,reordered+"&x=a+b"))
        diag={}
        raw=form("https://evil.example/")+form(reordered)
        result=submission(raw,CONSENT,expected,diag)
        self.assertIn(b"continue=",result)
        self.assertEqual(diag["continuation_invalid"],1)
        self.assertEqual(diag["eligible_forms"],1)
    def test_diagnostics_no_values(self):
        from tethys_evidence.lens_consent import safe_consent_schema
        from tethys_evidence.visual_normalize import merge_visual
        diag={}
        with self.assertRaises(FetchError):
            submission(form(URL+"&token=PRIVATE_TOKEN"),CONSENT,URL,diag)
        self.assertEqual(diag["continuation_mismatch"],1)
        self.assertEqual(diag["outcome"],"no_unique_choice")
        diag["secret"]="PRIVATE_TOKEN"
        diag["hidden_fields"]="PRIVATE_TOKEN"
        self.assertNotIn("PRIVATE_TOKEN",str(safe_consent_schema(diag)))
        r=merge_visual([{"provider":"google_lens","status":"unavailable","error":"provider_consent_schema",
                         "http_trace":[{"method":"GET","http_status":200,"consent_schema":diag}]}],"product")
        self.assertNotIn("PRIVATE_TOKEN",str(r))
        self.assertEqual(r["providers"][0]["http_trace"][0]["consent_schema"]["continuation_mismatch"],1)
