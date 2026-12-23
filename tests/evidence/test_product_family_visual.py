import unittest
from tethys_remote.family_visual import family_request,FAMILY_HEADER
from tethys_remote.ingress import extend_config,family_visual_config,FAMILY_ANCHOR, integrated_family_config, remove_ai_rate_limits
from tethys_quality.policy import family_visual_settings,installed_video_pool,installed_extended_pool
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c003_config

REQ={"profile":"standard","url":"https://example.org/picture.jpg","mode":"visual_similarity","providers":["yandex_cbir"]}
class BrowserVisualTests(unittest.TestCase):
    def test_identity_server_side_and_scope(self):
        row={"action":"url_grant","session":"a"*32,"request":REQ}
        a=family_request("consent",{FAMILY_HEADER:b"family1"},row)
        b=family_request("consent",{FAMILY_HEADER:b"family2"},row)
        self.assertNotEqual(a["user"],b["user"])
        self.assertEqual(a["chat"],"browser_"+"a"*32)
        for headers,bad in (({},row),({FAMILY_HEADER:b"family1"},row|{"user":"forged"}),
             ({FAMILY_HEADER:b"family1"},row|{"request":REQ|{"profile":"invalid"}}),
             ({FAMILY_HEADER:b"family1"},row|{"action":"execute"})):
            with self.assertRaises(ValueError):
                family_request("consent",headers,bad)
        with self.assertRaises(ValueError):
            family_request("model",{FAMILY_HEADER:b"family1"},{"action":"execute","session":"a"*32,"request":{"operation":"fetch","profile":"standard","url":REQ["url"]}})
    def test_preview_is_family_only_and_bound_to_original(self):
        import base64
        from tethys_evidence.gateway_local import LocalGateway
        from tethys_evidence.gateway_backend import validate_backend
        from tethys_evidence.gateway_contract import Principal
        raw=b"original image"; jpeg=b"\xff\xd8preview\xff\xd9"
        def backend(row):
            validate_backend(row,profile_visual=("private","tor"))
            self.assertEqual(row,{"operation":"image_preview_live","profile":"tor","url":REQ["url"]})
            return {"status":"ok","profile":"tor","mime":"image/jpeg",
                    "data_b64":base64.b64encode(raw).decode(),"preview_b64":base64.b64encode(jpeg).decode()}
        gateway=LocalGateway(backend,profile_search=("private","tor"),profile_fetch=("private","tor"),profile_visual=("private","tor"))
        request={"profile":"tor","url":REQ["url"]}
        row=family_request("consent",{FAMILY_HEADER:b"family1"},{"action":"image_preview","session":"a"*32,"request":request})
        result=gateway.handle("consent",row)
        self.assertEqual(result["status"],"ok")
        self.assertNotIn("data_b64",result)
        self.assertEqual(base64.b64decode(result["preview_b64"]),jpeg)
        principal=Principal(row["user"],row["chat"],("standard","private","tor"))
        self.assertEqual(gateway.vault.items[result["attachment_id"]].data,raw)
        self.assertEqual(gateway.vault.items[result["attachment_id"]].owner,principal)
        self.assertEqual(gateway.handle("consent",row|{"user":"ordinary_ai"})["status"],"blocked")

    def test_family_config_preserves_ai_suffix_and_requires_exact_origin(self):
        base=c003_config.nginx_config("10.0.0.10","10.0.0.11","family.example.org","10.0.0.12")
        accepted=extend_config(base,base,"10.0.0.10")
        candidate=family_visual_config(accepted,accepted,"family.example.org")
        self.assertTrue(candidate.endswith(accepted.split(FAMILY_ANCHOR,1)[1]))
        self.assertIn('if ($http_origin != "https://family.example.org")',candidate)
        self.assertIn("proxy_set_header X-Tethys-Family-User $remote_user;",candidate)
        self.assertIn("location ~ ^/(image|image_proxy|favicon_proxy|stats|metrics)(/|$)",candidate)
        self.assertEqual(candidate.count("listen "),accepted.count("listen "))
        self.assertEqual(candidate.count("auth_basic_user_file "),accepted.count("auth_basic_user_file "))
        with self.assertRaises(ValueError):
            family_visual_config(accepted+"\n",accepted,"family.example.org")
    def test_native_footer_link_is_exact_optional_settings(self):
        cfg=family_visual_settings(["sepiasearch"])
        self.assertEqual(cfg["brand"]["custom"]["links"],{"Reverse image search":"/reverse-image"})
        self.assertEqual(installed_video_pool(cfg),("youtube","sepiasearch"))
        self.assertEqual(installed_extended_pool(cfg,"science"),("crossref",))
        cfg["brand"]["custom"]["links"]["Unreviewed"]="https://example.org/"
        with self.assertRaises(ValueError):
            installed_video_pool(cfg)

    def test_integrated_family(self):
        base=c003_config.nginx_config("10.0.0.10","10.0.0.11","family.example.org","10.0.0.12")
        old=extend_config(base,base,"10.0.0.10")
        old=remove_ai_rate_limits(family_visual_config(old,old,"family.example.org"))
        new=integrated_family_config(old)
        self.assertEqual(new.count('sub_filter "</head>"'),2)
        self.assertEqual(new.split("listen 127.0.0.1:18444 ssl;")[1],old.split("listen 127.0.0.1:18444 ssl;")[1])
        self.assertEqual(integrated_family_config(new),new)
        for profile in ("private","tor"):
            request={"operation":"search","profile":profile,"category":"standard","query":"test","engine":"bing"}
            result=family_request("model",{FAMILY_HEADER:b"family1"},{"action":"execute","session":"a"*32,"request":request})
            self.assertEqual(result["request"],request)
            request=REQ|{"profile":profile}
            self.assertEqual(family_request("consent",{FAMILY_HEADER:b"family1"},{"action":"url_grant","session":"a"*32,"request":request})["request"],request)
