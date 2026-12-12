import contextlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_q_quality_migrate as op
from tethys_quality.quality_migration import transition,MUTABLE,OLD
from tethys_quality.product_migration import canonical,sha

REV="a"*40

def fixture():
    cfg=canonical({"revision":OLD,"gateway_uid":123})
    return {"settings":b"settings","ingress":b"ingress","local_config":cfg,
            "local_manifest":canonical({"revision":OLD,"config_sha256":sha(cfg)}),
            "remote_manifest":canonical({"revision":OLD,"candidate":sha(b"ingress")})}

class QualityOperatorTests(unittest.TestCase):
    def test_switch_and_restore_modify_only_revision_files(self):
        before=fixture()
        after=transition(before,REV)
        c=Mock()
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            paths={k:Path(tmp)/k for k in before}
            for k,v in paths.items():
                v.write_bytes(before[k])
            def current(_):
                return {k:v.read_bytes() for k,v in paths.items()}
            def atomic(path,data):
                path.write_bytes(data)
            for obj,name,value in ((op.product,"quiescent",Mock()),(op.product,"verify_fixed",Mock()),
                (op.product,"read_files",current),(op.product,"invariants",lambda _:{ "fixture":True}),
                (op.product,"paths",lambda _:paths),(op.p,"checkout",Mock()),
                (op.p,"import_check",lambda _:{"fixture":True}),(op.product,"import_remote",Mock()),
                (op.product,"asset_access",Mock())):
                stack.enter_context(patch.object(obj,name,value))
            write=stack.enter_context(patch.object(op.p,"atomic",side_effect=atomic))
            op.switch(c,REV,before,after,{"fixture":True})
            self.assertEqual(current(c),after)
            self.assertEqual({x.args[0] for x in write.call_args_list},{paths[k] for k in MUTABLE})
            write.reset_mock()
            op.switch(c,OLD,after,before,{"fixture":True})
            self.assertEqual(current(c),before)
            self.assertEqual(write.call_count,3)
            paths["ingress"].write_bytes(b"drift")
            write.reset_mock()
            with self.assertRaisesRegex(ValueError,"configuration_drift_ingress"):
                op.switch(c,REV,before,after,{"fixture":True})
            write.assert_not_called()

    def test_comparison_failure_does_not_transfer_or_stop_services(self):
        before=fixture()
        report={"checks":{},"probes":{}}
        with contextlib.ExitStack() as stack:
            for obj,name,value in ((op.m,"revisions",Mock()),
                (op.m,"git",Mock(return_value="src/tethys_quality/quick.py\nsrc/tethys_evidence/visual_normalize.py")),
                (op.batch,"trusted_candidate",Mock(return_value=Mock())),
                (op,"accepted",Mock(return_value=((),b"",before))),
                (op.product,"invariants",Mock(return_value={})),(op,"check_install",Mock()),
                (op,"compare_live",Mock(return_value={"checks":{"reference_targets":False},"probes":{}}))):
                stack.enter_context(patch.object(obj,name,value))
            transfer=stack.enter_context(patch.object(op.product,"transfer"))
            freeze=stack.enter_context(patch.object(op.product,"freeze"))
            backup=stack.enter_context(patch.object(op,"save"))
            op.run("apply",REV,report)
            self.assertEqual(report["failed_stage"],"comparison")
            self.assertEqual(report["error"],"quality_comparison_incomplete")
            transfer.assert_not_called()
            freeze.assert_not_called()
            backup.assert_not_called()

    def test_lookup_cache_preserves_fields_without_a_second_uncached_call(self):
        row={"status":"partial","evidence":[{"url":"https://example.org/"}],"competing_contexts":False,"evidence_url_count":1,"cache_remaining_seconds":60}
        report={"checks":{},"probes":{}}
        with patch.object(op.local,"client",side_effect=[row,row|{"cache_hit":True}]) as call:
            op.lookup_gate(report)
            self.assertTrue(report["checks"]["lookup_cache"])
            self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args_list[0].args,call.call_args_list[1].args)
        with patch.object(op.local,"client",return_value=row|{"cache_remaining_seconds":0}) as call:
            op.lookup_gate({"checks":{},"probes":{}})
            call.assert_called_once()

    def test_old_legacy_response_cannot_pass_new_field_gate(self):
        with patch.object(op.local,"client",return_value={"status":"ok","evidence":[{"url":"https://example.org/"}]}):
            with self.assertRaisesRegex(RuntimeError,"lookup_quality_fields"):
                op.lookup_gate({"checks":{},"probes":{}})
