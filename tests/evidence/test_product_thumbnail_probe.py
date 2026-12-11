import base64
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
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
        self.assertFalse(result["both_target_engines_observed"])
        self.assertEqual(result["coverage_summary"]["bing images"]["syntax_admitted_percent"],0.0)
        self.assertIsNone(result["coverage_summary"]["google cse images"]["syntax_admitted_percent"])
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

    def test_overlap_counted_once_in_all_and_per_engine(self):
        rows={"results":[{"engines":["bing images","google cse images"],"thumbnail_src":"https://example.org/a.png"},
                         {"engine":"google cse images","thumbnail_src":"https://example.org/a?x=1"}],
              "unresponsive_engines":[["google cse images","Suspended: too many requests"],["bing images","private unknown"]]}
        search=Mock(return_value=(200,"application/json",json.dumps(rows).encode()))
        op=Mock(return_value={"status":"unavailable"})
        report=probe.observe(search,op)
        self.assertTrue(report["both_target_engines_observed"])
        self.assertEqual(report["coverage_summary"]["all"]["samples"],4)
        self.assertEqual(report["coverage_summary"]["bing images"]["syntax_admitted_percent"],100.0)
        self.assertEqual(report["coverage_summary"]["google cse images"]["syntax_admitted_percent"],50.0)
        self.assertIn({"engine":"google cse images","reason":"rate_limited","suspended":True},report["searches"][0]["image_engine_failures"])
        self.assertNotIn("private unknown",json.dumps(report))

    def test_diagnostic_cli_partial_retained_and_bad_protocol_refused(self):
        expected={"checkpoint":"C003-cse-diagnostics","status":"partial","checks":{"metrics_endpoint":True}}
        with patch.object(probe.m,"command",return_value=SimpleNamespace(returncode=1,stdout=json.dumps(expected).encode())):
            self.assertEqual(probe.diagnostic(),expected)
        with patch.object(probe.m,"command",return_value=SimpleNamespace(returncode=0,stdout=b'{"checkpoint":"unrelated"}')):
            self.assertEqual(probe.diagnostic(),{"status":"unavailable","error":"diagnostic_protocol"})

    def test_diagnostic_deadline_does_not_discard_trial(self):
        import subprocess
        with patch.object(probe.m,"command",side_effect=subprocess.TimeoutExpired("fixture",25)):
            self.assertEqual(probe.diagnostic(),{"status":"unavailable","error":"diagnostic_protocol"})

    def test_cdn_trial_uses_one_sample_per_engine_without_direct_retry(self):
        bing="https://tse1.mm.bing.net/th?id=OIP.abcdefgh1234&pid=Api"
        google="https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9Gcabcdefgh1234"
        rows={"results":[{"engine":"bing images","thumbnail_src":bing},
                         {"engine":"google cse images","thumbnail_src":google},
                         {"engine":"bing images","thumbnail_src":bing+"&w=200"},
                         {"engine":"google cse images","thumbnail_src":"https://example.org/a?token=private"}]}
        search=Mock(return_value=(200,"application/json",json.dumps(rows).encode()))
        op=Mock(side_effect=[{"status":"unavailable","error":"thumbnail_acquisition","acquisition_reason":"image_http_status","http_status":403},
                             {"status":"unavailable","error":"thumbnail_acquisition","acquisition_reason":"body_budget"}])
        result=probe.observe(search,op,cdn_samples=True)
        self.assertEqual(search.call_count,2)
        self.assertEqual(op.call_count,2)
        self.assertEqual([x.args[0]["url"] for x in op.call_args_list],[bing,google])
        self.assertEqual(result["raster_attempts"],2)
        self.assertEqual(result["cdn_rasters"]["bing_cdn"]["http_status"],403)
        self.assertEqual(result["cdn_rasters"]["google_cdn"]["acquisition_reason"],"body_budget")
        self.assertEqual(result["candidate_coverage"]["all"]["admitted_percent"],75.0)
        self.assertNotIn("thumbnail",result)
        self.assertNotIn("https:",json.dumps(result))
        self.assertNotIn("private",json.dumps(result))

    def test_cdn_trial_refuses_cross_engine_and_missing_samples(self):
        google="https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9Gcabcdefgh1234"
        search=Mock(return_value=(200,"application/json",json.dumps({"results":[{"engine":"bing images","thumbnail_src":google}]}).encode()))
        op=Mock()
        report=probe.observe(search,op,cdn_samples=True)
        op.assert_not_called()
        self.assertEqual(report["raster_attempts"],0)
        self.assertEqual(report["cdn_rasters"]["google_cdn"]["status"],"not_sampled")
        self.assertEqual(report["cdn_rasters"]["bing_cdn"]["status"],"not_sampled")
