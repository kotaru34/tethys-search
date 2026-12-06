"""Operator-only fixture fallback; mocked workers, no external traffic."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location("candidate_operator",ROOT/"scripts/c006_c007.py")
operator=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(operator)

BASE={"operation":"visual_search","profile":"standard","providers":["yandex_cbir","bing_visual"],
      "consent":True,"mode":"product","fixture":"nalgene_public","crop":[240,405,480,955]}

class VisualFixtureTests(unittest.TestCase):
    def test_acquisition_failure_never_uploads(self):
        with patch.object(operator,"network",side_effect=[
            {"status":"unavailable","error":"image_http_status","http_status":429},
            {"status":"unavailable","error":"image_http_status","http_status":404}]) as network, patch.object(operator,"offline") as offline:
            result=operator.visual_search(BASE)
        self.assertEqual(result["error"],"visual_fixture_unavailable")
        self.assertEqual([x["http_status"] for x in result["acquisition"]],[429,404])
        self.assertEqual([x.args[0]["operation"] for x in network.call_args_list],
                         ["fetch_public_image","fetch_public_image"])
        offline.assert_not_called()
    def test_mirror_then_one_upload_per_provider(self):
        with patch.object(operator,"network",side_effect=[
            {"status":"unavailable","error":"image_http_status","http_status":403},
            {"status":"ok","data_b64":"raw","http_status":200,"mime":"image/jpeg","bytes":42},
            {"status":"unavailable","error":"provider_challenge"},
            {"status":"unavailable","error":"provider_signature_required"}]) as network, patch.object(operator,"offline",side_effect=[
                {"status":"ok","data_b64":"clean","sha256":"digest"},
                {"status":"unavailable","providers":[]}]) as offline:
            result=operator.visual_search(BASE)
        self.assertEqual(result["stage"],"visual_providers")
        self.assertEqual([x["source"] for x in result["acquisition"]],["wikimedia","flickr_original"])
        self.assertTrue(all("data_b64" not in x for x in result["acquisition"]))
        calls=[x.args[0] for x in network.call_args_list]
        self.assertEqual([x["operation"] for x in calls],["fetch_public_image","fetch_public_image","visual_upload","visual_upload"])
        self.assertEqual([x["provider"] for x in calls[2:]],BASE["providers"])
        self.assertTrue(all(x["image_b64"]=="clean" for x in calls[2:]))
        self.assertEqual(offline.call_args_list[0].args[0]["crop"],BASE["crop"])
    def test_primary_success_skips_mirror_and_invalid_image_never_uploads(self):
        with patch.object(operator,"network",return_value={"status":"ok","data_b64":"raw","http_status":200}) as network, patch.object(operator,"offline",return_value={"status":"rejected","error":"invalid_image"}):
            result=operator.visual_search(BASE)
        self.assertEqual(network.call_count,1)
        self.assertEqual(result["stage"],"image_normalization")
    def test_unknown_fixture_and_mixed_input_denied(self):
        with patch.object(operator,"network") as network:
            for row in (BASE|{"fixture":"other"},BASE|{"url":"https://example.com/image.jpg"},BASE|{"consent":False}):
                with self.assertRaises(RuntimeError):
                    operator.visual_search(row)
        network.assert_not_called()
