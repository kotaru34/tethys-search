import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_product_migrate as op

class ProductOperatorTests(unittest.TestCase):
    def test_freeze_checks_connections_before_stopping_any_service(self):
        c=Mock()
        with patch.object(op,"quiescent",side_effect=RuntimeError("client_connections_active")),patch.object(op.p,"system") as system:
            with self.assertRaises(RuntimeError):
                op.freeze(c)
            system.assert_not_called()
    def test_freeze_refuses_connections_after_admission_stop(self):
        c=Mock()
        with patch.object(op,"quiescent",side_effect=[None,RuntimeError("client_connections_active")]),patch.object(op.p,"system") as system,patch.object(op.p,"pause") as pause:
            with self.assertRaises(RuntimeError):
                op.freeze(c)
            system.assert_called_once_with("stop",*op.remote.SOCKETS)
            pause.assert_not_called()
    def test_inspection_stops_before_transfer(self):
        c=Mock()
        report={"checks":{}}
        with patch.object(op.m,"revisions"),patch.object(op.m,"git",return_value=""),patch.object(op.batch,"trusted_candidate",return_value=c),patch.object(op,"preflight",return_value=((),b"",{}, {}, {})),patch.object(op,"cse_before",return_value={"status":"local_diagnostics_ready"}),patch.object(op,"transfer") as transfer:
            op.run("inspect","a"*40,report)
        self.assertEqual(report["status"],"inspection_ready")
        transfer.assert_not_called()
    def test_reject_bad_revision_before_constructing_state_path(self):
        for value in ("main","../state","a"*39):
            with self.assertRaises(RuntimeError):
                op.state_dir(value)
    def test_resume_preserves_existing_services_only(self):
        c=Mock()
        with patch.object(op.p,"idle"),patch.object(op.p,"resume") as local,patch.object(op.p,"system") as system:
            op.resume(c)
        local.assert_called_once_with()
        system.assert_called_once_with("start",*op.remote.SOCKETS)
