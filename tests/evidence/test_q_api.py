import json
import unittest
from unittest.mock import Mock
from tethys_quality.api import execute

class APITests(unittest.TestCase):
    def setUp(self):
        self.payload={"results":[{"url":"https://docs.frrouting.org/en/latest/bgp.html","title":"FRRouting BGP","content":"FRRouting BGP configuration","engine":"duckduckgo"}],
                      "unresponsive_engines":[]}
        self.request=Mock(return_value=(200,"application/json",json.dumps(self.payload).encode()))
    def test_profile_not_downgraded(self):
        for profile in ("private","tor"):
            self.assertEqual(execute(self.request,{"operation":"search","profile":profile,"query":"FRRouting"})["status"],"blocked")
        self.request.assert_not_called()
    def test_single_request_and_language(self):
        r=execute(self.request,{"operation":"search","query":"FRRouting BGP","category":"tech","language":"en","max_results":3})
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["returned_count"],1)
        self.request.assert_called_once()
        self.assertIn("duckduckgo",self.request.call_args.args[1]["engines"])
    def test_lookup_and_explicit_fetch(self):
        doc=Mock(return_value={"status":"ok","profile":"standard","url":"https://docs.frrouting.org/en/latest/bgp.html","markdown":"FRRouting BGP supports route policy."})
        r=execute(self.request,{"operation":"quick_lookup","query":"FRRouting","category":"tech","fetch_top":1},fetch_document=doc)
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["fetched_documents"],1)
        doc.assert_called_once()
    def test_unavailable_no_extra_queries(self):
        self.request.side_effect=OSError("bad")
        self.assertEqual(execute(self.request,{"operation":"search","query":"test"})["status"],"unavailable")
        self.request.assert_called_once()
