import unittest
from unittest.mock import Mock
from tethys_evidence.thumbnail_policy import thumbnail_target
from tethys_evidence.upload import fetch_public_image
from tethys_search.fetch_policy import FetchError
from tethys_search.fetch_transport import Reply
from tethys_quality.thumbnail_coverage import audit_results
from tethys_evidence.gateway_backend import validate_backend

B="https://tse1.mm.bing.net/th?id=OIP.abcdefgh1234&pid=Api&w=200"
G="https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9Gcabcdefgh1234&usqp=CAU"

class PolicyTests(unittest.TestCase):
    def test_exact_cdn_shapes_and_old_policy_separate(self):
        for url,kind in ((B,"bing_cdn"),(G,"google_cdn")):
            self.assertEqual(thumbnail_target(url),(url,kind))
            self.assertEqual(validate_backend({"operation":"thumbnail_live","profile":"standard","url":url})["url"],url)
            transport=Mock(profile="standard",extra=())
            transport.get.return_value=Reply(url,200,{"content-type":"image/jpeg"},b"fixture")
            self.assertEqual(fetch_public_image({"operation":"fetch_thumbnail_image","url":url},transport)["status"],"ok")
            transport.get.assert_called_once_with(url,follow=False,limit=2*1024*1024)
            transport.get.reset_mock()
            with self.assertRaises(FetchError):
                fetch_public_image({"operation":"fetch_public_image","url":url},transport)
            transport.get.assert_not_called()

    def test_unknown_queries_and_authority_denied(self):
        for url in (B+"&url=https://example.org",B+"&id=OIP.abcdefgh1234",B+"&token=abc",
                    B.replace("bing.net","bing.net.example.org"),B.replace("/th?","/other?"),
                    B.replace("https:","http:"),B.replace("tse1.mm.bing.net","127.0.0.1"),
                    G.replace("tbn:","https://"),G+"&q=tbn:anotherimage",G+"#x",B.replace("200","9999"),
                    G.replace("CAU","%0a"),"https://example.org/a?token=x"):
            with self.subTest(url=url),self.assertRaises(ValueError):
                thumbnail_target(url)

    def test_aggregate_candidate_coverage_keeps_old_baseline(self):
        report=audit_results({"results":[{"engine":"bing images","thumbnail_src":B},{"engine":"google cse images","thumbnail_src":G},{"thumbnail_src":"https://example.org/a?token=private"}]})
        self.assertEqual(report["coverage"]["all"]["effective_thumbnail"],{"query":3})
        self.assertEqual(report["candidate_thumbnail_classes"]["all"],{"bing_cdn":1,"google_cdn":1,"not_admitted":1})

    def test_rejection_classes_do_not_export_unknown_fields_or_values(self):
        import json
        report=audit_results({"results":[{"thumbnail_src":B+"&private_fixture=secret"},
                                         {"thumbnail_src":G+"&private_fixture=secret"},
                                         {"thumbnail_src":"https://example.org/a?token=private"},
                                         {"thumbnail_src":B+"&id=duplicate"}]})
        self.assertEqual(report["candidate_rejection_classes"]["all"],{"bing_unknown_fields":1,"google_unknown_fields":1,"query_shape":1,"unknown_cdn_or_path":1})
        self.assertNotIn("private_fixture",json.dumps(report))
        self.assertNotIn("secret",json.dumps(report))

    def test_signed_cdn_to_guarded_acquisition_and_real_raster(self):
        import hashlib
        import hmac
        import io
        from urllib.parse import urlencode
        from PIL import Image
        from tethys_evidence.thumbnail import render_signed_thumbnail
        from tethys_evidence.worker import handle
        secret="synthetic-fixture"
        source=io.BytesIO()
        Image.new("RGB",(640,480),"purple").save(source,format="PNG")
        for url in (B,G):
            with self.subTest(url=url):
                transport=Mock(profile="standard",extra=())
                transport.get.return_value=Reply(url,200,{"content-type":"image/png"},source.getvalue(),cache_ttl=30)
                network=Mock(side_effect=lambda row:fetch_public_image(row,transport))
                query=urlencode({"url":url,"h":hmac.new(secret.encode(),url.encode(),hashlib.sha256).hexdigest()})
                result=render_signed_thumbnail(query,secret,network,handle)
                self.assertEqual(result["status"],"ok")
                self.assertEqual(result["cache_ttl_seconds"],30)
                network.assert_called_once_with({"operation":"fetch_thumbnail_image","url":url})
                transport.get.assert_called_once_with(url,follow=False,limit=2*1024*1024)
                with Image.open(io.BytesIO(result["data"])) as im:
                    self.assertEqual(im.size,(320,240))
                network.reset_mock()
                altered=query.replace("abcdefgh1234","abcdefgh5678")
                self.assertNotEqual(altered,query)
                self.assertEqual(render_signed_thumbnail(altered,secret,network,handle)["status"],"blocked")
                network.assert_not_called()

    def test_bing_path_identifier_and_documented_display_parameters(self):
        for host in ("th.bing.com","tse4.mm.bing.net","www.bing.com"):
            url="https://"+host+"/th/id/OIP.abcdefgh1234?w=237&h=180&c=7&r=0&o=5&pid=1.7"
            self.assertEqual(thumbnail_target(url),(url,"bing_cdn"))
            self.assertEqual(thumbnail_target(url.replace("1.7","1.20"))[1],"bing_cdn")
            self.assertEqual(thumbnail_target(url+"&dpr=1.25")[1],"bing_cdn")
            transport=Mock(profile="standard",extra=())
            transport.get.return_value=Reply(url,200,{"content-type":"image/jpeg"},b"fixture")
            self.assertEqual(fetch_public_image({"operation":"fetch_thumbnail_image","url":url},transport)["status"],"ok")
            transport.get.assert_called_once_with(url,follow=False,limit=2*1024*1024)
        for url in ("https://th.bing.com/th/id/R.abcdefgh1234?pid=ImgRaw",
                    "https://th.bing.com/th/id/OIP.abcdefgh1234?pid=1.7&id=OIP.abcdefgh5678",
                    "https://th.bing.com/th/id/OIP.abcdefgh1234?riu=https://example.org",
                    "https://th.bing.com/th?q=coffee&pid=1.7",
                    "https://th.bing.com.evil.example/th/id/OIP.abcdefgh1234?pid=1.7"):
            with self.subTest(url=url),self.assertRaises(ValueError):
                thumbnail_target(url)
