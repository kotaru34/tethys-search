import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_profile_visual_followup as op

class VisualFollowupTests(unittest.TestCase):
    def fixture(self):
        data=b"fixture-image"
        acquire=Mock(return_value={"status":"ok","http_status":200,
            "bytes":len(data),"mime":"image/jpeg","data_b64":base64.b64encode(data).decode()})
        def consent(action,row):
            return {"status":"ok","profile":row["profile"]}|(
                {"attachment_id":"img-secret"} if action=="attachment_add" else
                {"consent_id":"grant-secret"} if action=="attachment_grant" else {})
        return acquire,Mock(side_effect=consent)
    def test_attachment_one_upload_and_cleanup(self):
        for role in ("private","tor"):
            acquire,consent=self.fixture()
            model=Mock(return_value={"status":"ok","profile":role,"stage":"visual_providers",
                "providers":[{"provider":"yandex_cbir","http_status":200}],
                "matches":[{"source_url":"https://example.org/private","identity_verified":False,
                            "evidence":[{"provider":"yandex_cbir"}]}]})
            result=op.attachment_trial(role,acquire,consent,model)
            self.assertTrue(result["content_observed"])
            self.assertTrue(result["attachment_removed"])
            acquire.assert_called_once_with({"operation":"fetch_public_image","url":op.FIXTURE})
            model.assert_called_once()
            self.assertEqual(model.call_args.args[0]["profile"],role)
            self.assertEqual([x.args[0] for x in consent.call_args_list],["attachment_add","attachment_grant","attachment_remove"])
            self.assertTrue(all(x.args[1]["profile"]==role for x in consent.call_args_list))
            raw=json.dumps(result)
            for value in ("data_b64","img-secret","grant-secret","https://"):
                self.assertNotIn(value,raw)
    def test_failed_acquisition_no_upload(self):
        acquire=Mock(return_value={"status":"unavailable","http_status":403,"error":"image_http_status"})
        consent,model=Mock(),Mock()
        result=op.attachment_trial("tor",acquire,consent,model)
        self.assertEqual(result["acquisition"]["http_status"],403)
        self.assertFalse(result["provider_attempted"])
        consent.assert_not_called()
        model.assert_not_called()
    def test_provider_refusal_is_retained_and_not_retried(self):
        acquire,consent=self.fixture()
        model=Mock(return_value={"profile":"tor","status":"unavailable","stage":"visual_providers",
            "providers":[{"provider":"yandex_cbir","http_status":403,"status":"blocked"}]})
        result=op.attachment_trial("tor",acquire,consent,model)
        self.assertTrue(result["provider_observed"])
        self.assertFalse(result["content_observed"])
        self.assertTrue(result["attachment_removed"])
        model.assert_called_once()
    def test_cleanup_when_execute_raises(self):
        acquire,consent=self.fixture()
        model=Mock(side_effect=OSError("fixture"))
        with self.assertRaises(OSError):
            op.attachment_trial("private",acquire,consent,model)
        self.assertEqual(consent.call_args.args[0],"attachment_remove")
