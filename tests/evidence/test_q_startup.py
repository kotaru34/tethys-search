import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from c006_c007_q_batch import diagnostic_indicators
from tethys_quality.policy import trial_settings,production_settings

class StartupTests(unittest.TestCase):
    def test_isolated_qwant_network(self):
        for config in (trial_settings("a"*64),production_settings(["qwant videos"])):
            rows={x["name"]:x for x in config["engines"]}
            self.assertNotIn("qwant",rows)
            self.assertNotIn("network",rows["qwant videos"])
            self.assertEqual(config["outgoing"]["networks"]["qwant"],{})
    def test_safe_diagnostics(self):
        raw="Traceback (most recent call last)\nKeyError: 'qwant'\nsecret=x\nhttps://private.example/path"
        self.assertEqual(diagnostic_indicators(raw),["missing_network_or_setting","qwant_network_missing","traceback"])
        self.assertEqual(diagnostic_indicators("ordinary HTTP 429; user secret=x"),[])
