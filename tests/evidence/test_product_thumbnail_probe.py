import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c003_thumbnail_probe as probe

class ProbeTests(unittest.TestCase):
    def test_fixed_queries_one_raster_no_raw_data_or_urls(self):
        raw=b"\xff\xd8fixture\xff\xd9"
        search=Mock(return_value=(200,"application/json",json.dumps({"results":[{"engine":"bing images","thumbnail_src":"https://example.org/a?token=private","img_src":"https://example.org/a"}],"unresponsive_engines":[["google cse images","private"]]}).encode()))
        op=Mock(return_value={"status":"ok","data_b64":base64.b64encode(raw).decode(),"bytes":len(raw),"mime":"image/jpeg","cache_ttl_seconds":30})
        result=probe.observe(search,op)
        self.assertEqual(search.call_count,2)
        op.assert_called_once_with({"operation":"thumbnail_live","profile":"standard","url":probe.FIXTURE})
        self.assertTrue(result["syntactic_samples_present"])
        self.assertEqual(result["thumbnail"]["status"],"ok")
        self.assertEqual(result["thumbnail"]["bytes"],len(raw))
        self.assertNotIn("private",json.dumps(result))
        self.assertNotIn("https:",json.dumps(result))
        self.assertNotIn("data_b64",json.dumps(result))
    def test_failure_retained_without_retry(self):
        search=Mock(side_effect=OSError("private"))
        op=Mock(return_value={"status":"rate_limited","error":"c005_busy"})
        result=probe.observe(search,op)
        self.assertEqual(search.call_count,2)
        self.assertEqual(op.call_count,1)
        self.assertFalse(result["syntactic_samples_present"])
        self.assertEqual(result["thumbnail"]["error"],"c005_busy")
        self.assertNotIn("private",json.dumps(result))
    def test_invalid_raster_reply_not_accepted(self):
        search=Mock(return_value=(200,"application/json",b'{"results":[]}'))
        op=Mock(return_value={"status":"ok","data_b64":"bm90IGpwZWc=","bytes":8,"mime":"image/jpeg"})
        self.assertEqual(probe.observe(search,op)["thumbnail"]["status"],"unavailable")
