import unittest
from unittest.mock import Mock,patch
from html import escape
from tethys_evidence.lens import lens
from tethys_evidence.lens_consent import submission,Session
from tethys_search.fetch_policy import FetchError

URL="https://www.google.com/search?vsrid=fixture&udm=37"
CONSENT="https://consent.google.com/m?continue=fixture"
PAGE=b'<a class="LBcIee" href="https://shop.example.org/item"><span class="Yt787">Bottle model</span></a>'
def form(url=URL,action="https://consent.google.com/save",label="Reject all"):
    return ('<form action="'+action+'" method="post"><input type="hidden" name="continue" value="'+escape(url,quote=True)+'"><input type="hidden" name="set_eom" value="true"><button>'+label+'</button></form>').encode()

class ConsentTests(unittest.TestCase):
    def test_real_form_only(self):
        data=submission(form(),CONSENT,URL)
        self.assertIn(b"set_eom=true",data)
        for raw in (form("https://evil.example/"),form(action="https://evil.example/save"),form(label="Accept all"),form()+form()):
            with self.assertRaises(FetchError):
                submission(raw,CONSENT,URL)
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
