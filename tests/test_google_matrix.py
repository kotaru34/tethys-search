from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import google_matrix as g

class GoogleMatrixTests(unittest.TestCase):
    def test_ten_distinct_routes(self):
        self.assertEqual(len(g.matrix()),10)
        self.assertEqual(len({r["id"] for r in g.matrix()}),10)

    def test_native_stops_on_denial(self):
        p=Mock(return_value={"status":"failed","error_classes":["forbidden"]})
        self.assertEqual(len(g.native_probe_once(p)),1)
        p.assert_called_once_with("google","FreeBSD documentation","en")

    def test_second_only_after_success(self):
        p=Mock(return_value={"status":"ok","results":10})
        self.assertTrue(g.accepted(g.native_probe_once(p)))
        self.assertEqual(p.call_count,2)

    def test_provenance_cannot_be_substituted(self):
        good={"status":"ok","results":10,"foreign_results":0,"foreign_errors":0,"unresponsive":0}
        self.assertTrue(g.accepted([good,good]))
        self.assertFalse(g.accepted([good,dict(good,foreign_results=1)]))
        self.assertFalse(g.accepted([good]))
        self.assertFalse(g.accepted([good,dict(good,results=0)]))

    def test_other_sources_never_count_as_google(self):
        rows=g.fill_matrix({"startpage":True,"ecosia":True,"google cse":True},[],"abc")
        self.assertEqual(len(rows),10)
        self.assertTrue(all(r["status"]!="live_pass" for r in rows))
        self.assertEqual(rows[6]["status"],"not_tested")

    def test_git_blob(self):
        self.assertEqual(g.git_blob(b""),"e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")

if __name__=="__main__":unittest.main()
