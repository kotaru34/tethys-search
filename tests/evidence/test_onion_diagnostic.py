import base64
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c004_onion_diagnostic as op

def onion():
    key=bytes(range(32)); version=b"\x03"
    checksum=hashlib.sha3_256(b".onion checksum"+key+version).digest()[:2]
    return "http://"+base64.b32encode(key+checksum+version).decode().lower()+".onion/"

def response(rows,errors=()):
    return 200,"application/json",json.dumps({"results":rows,"unresponsive_engines":list(errors)}).encode()

class OnionDiagnosticTests(unittest.TestCase):
    def test_exact_payload_and_drop_counts(self):
        valid={"url":onion(),"title":"Tor Project","engine":"ahmia"}
        req=Mock(return_value=response([valid,valid,valid|{"url":"https://example.org/"},valid|{"title":""},valid|{"engine":"other"}]))
        report=op.native_probe(req,"Tor Project","en")
        self.assertEqual(report["raw_rows"],5)
        self.assertEqual(report["normalized_rows"],1)
        self.assertEqual(report["returned_rows"],1)
        self.assertEqual(report["classification"],{"admitted":1,"duplicate":1,"empty_title":1,"foreign_engine":1,"invalid_or_nononion_url":1})
        req.assert_called_once()
        self.assertNotIn(".onion",json.dumps(report))
    def test_normalization_loss_is_distinct_from_empty(self):
        report=op.native_probe(Mock(return_value=response([{"url":"http://old.onion/","title":"old","engine":"ahmia"}])),"Tor Project","en")
        self.assertEqual(report["diagnosis"],"normalization_dropped_all")
        self.assertEqual(report["raw_rows"],1)
        self.assertEqual(report["normalized_rows"],0)
    def test_fresh_form_result_and_exact_xpath(self):
        home=b'<form id="searchForm"><input type="hidden" name="abcdef" value="012345"></form>'
        html=('<div id="ahmiaResultsPage"><li class="result extra"><h4><a href="/redirect/?redirect_url='+onion()+'">Example</a></h4></li></div>').encode()
        get=Mock(side_effect=[(200,home),(200,html)])
        r=op.direct_probe(get,"Tor Project")
        self.assertEqual(r["diagnosis"],"direct_valid_results")
        self.assertEqual(r["html_result_rows"],1)
        self.assertEqual(r["pinned_xpath_rows"],0)
        self.assertEqual(r["valid_onion_links"],1)
        self.assertNotIn("012345",json.dumps(r))
        self.assertNotIn(".onion",json.dumps(r))
        self.assertEqual(get.call_count,2)
    def test_no_retry_on_engine_refusal(self):
        req=Mock(return_value=response([], [["ahmia","access denied"]]))
        get=Mock()
        r=op.observations(req,get)
        self.assertEqual(list(r),["control"])
        req.assert_called_once()
        get.assert_not_called()
    def test_empty_page_and_redirect_stops(self):
        home=b'<form id="searchForm"><input type="hidden" name="abcdef" value="012345"></form>'
        get=Mock(side_effect=[(200,home),(302,b"")])
        req=Mock(return_value=response([]))
        r=op.observations(req,get)
        self.assertEqual(r["fresh_form"]["search_http_status"],302)
        req.assert_called_once()
        self.assertEqual(get.call_count,2)
        get=Mock(side_effect=[(200,home),(200,b'<div id="ahmiaResultsPage"><p id="noResults">empty</p></div>')])
        self.assertEqual(op.direct_probe(get,"Tor Project")["diagnosis"],"direct_explicit_empty")
