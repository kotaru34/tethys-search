import json
import unittest
from tethys_quality.browser_capture import audit_har,MAX_ENTRIES

def entry(url,kind="image",status=200,**extra):
    return {"request":{"url":url,"headers":[{"name":"Authorization","value":"synthetic-private"}]},
            "response":{"status":status,"content":{"text":"fixture private body"}}, "_resourceType":kind}|extra

class BrowserCaptureTests(unittest.TestCase):
    def test_origin_port_and_resource_class_without_url_or_payload(self):
        rows=[entry("https://family.example.org/search","document"),
              entry("https://family.example.org:443/image?url=fixture",status=404),
              entry("https://family.example.org:8443/a.png"),
              entry("https://cdn.example.org/pixel?private=1",status=0),
              entry("https://family.example.org.other/a.js","script"),
              entry("data:image/png;base64,private"),
              entry("wss://family.example.org/ws","websocket")]
        report=audit_har({"log":{"entries":rows}},"https://family.example.org")
        self.assertEqual(report["counts"],{"external":3,"inline":1,"same_origin":2,"websocket":1})
        self.assertEqual(report["native_proxy_statuses"],{"http_error":1})
        self.assertEqual(report["by_resource_type"]["image"]["external"],2)
        self.assertEqual(report["http_status_classes"]["no_http_response"],1)
        self.assertEqual(report["external_http_entries_observed"],3)
        text=json.dumps(report)
        for value in ("example.org","private","Authorization","fixture"):
            self.assertNotIn(value,text)

    def test_relative_and_external_redirects_and_cache_markers(self):
        a=entry("https://family.example.org/old","document",302)
        a["response"]["redirectURL"]="/new"
        b=entry("https://family.example.org/new","document",302)
        b["response"]["redirectURL"]="https://elsewhere.example.org/page"
        c=entry("https://family.example.org/cache","image",200,_fromDiskCache=True)
        report=audit_har({"log":{"entries":[a,b,c]}},"https://family.example.org/")
        self.assertEqual(report["redirect_target_classes"],{"same_origin":1,"external":1})
        self.assertEqual(report["explicit_cache_or_service_worker_entries"],1)
        self.assertEqual(report["external_http_entries_observed"],0)
        self.assertEqual(report["same_origin_entries_observed"],3)

    def test_truncation_unknown_type_and_invalid_capture(self):
        report=audit_har({"log":{"entries":[entry("https://family.example.org/x","arbitrary")]* (MAX_ENTRIES+1)}},"https://family.example.org")
        self.assertTrue(report["input_truncated"])
        self.assertFalse(report["complete_within_entry_budget"])
        self.assertEqual(report["missing_resource_type"],MAX_ENTRIES)
        self.assertEqual(set(report["by_resource_type"]),{"unknown"})
        report=audit_har({"log":{"entries":[{},entry("http://[bad",status=0)]}},"https://family.example.org")
        self.assertFalse(report["complete_within_entry_budget"])
        self.assertEqual(report["counts"],{"invalid":2})
        for payload,base in (({},"https://family.example.org"),({"log":{"entries":[]}},"https://family.example.org/path"),({"log":{"entries":[]}},"https://u:p@family.example.org")):
            with self.assertRaises(ValueError):
                audit_har(payload,base)

    def test_empty_capture_is_not_a_privacy_claim(self):
        report=audit_har({"log":{"entries":[]}},"https://family.example.org")
        self.assertEqual(report["entries_examined"],0)
        self.assertEqual(report["same_origin_entries_observed"],0)
        self.assertNotIn("passed",report)

    def test_long_query_does_not_change_origin_classification(self):
        row=entry("https://family.example.org/image?url="+"a"*4000)
        report=audit_har({"log":{"entries":[row]}},"https://family.example.org")
        self.assertEqual(report["counts"],{"same_origin":1})
        self.assertEqual(report["native_proxy_statuses"],{"success":1})
