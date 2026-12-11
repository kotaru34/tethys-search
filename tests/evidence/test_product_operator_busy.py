import contextlib
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007 as op
from tethys_evidence.gateway_dispatch import public_response

class GateError(Exception):
    pass

class OperatorBusyTests(unittest.TestCase):
    def fake(self,lock):
        return SimpleNamespace(lock=lock,base=SimpleNamespace(GateError=GateError))
    def test_exact_preentry_busy_is_nonfatal_without_work(self):
        @contextlib.contextmanager
        def lock():
            raise GateError("C005 job already running")
            yield
        with patch.object(op,"c",self.fake(lock)),patch.object(op,"preflight") as pre,patch.object(op,"search_live") as search:
            result=op.run_locked({"operation":"search_live"})
        self.assertEqual(result,{"status":"rate_limited","error":"c005_busy"})
        pre.assert_not_called()
        search.assert_not_called()
        self.assertEqual(public_response("search_live",result)["error"],"c005_busy")
    def test_same_message_inside_lock_is_not_downgraded(self):
        with patch.object(op,"c",self.fake(contextlib.nullcontext)),patch.object(op,"preflight"),patch.object(op,"search_live",side_effect=GateError("C005 job already running")):
            with self.assertRaises(GateError):
                op.run_locked({"operation":"search_live"})
    def test_unrelated_preentry_failure_is_not_downgraded(self):
        @contextlib.contextmanager
        def lock():
            raise GateError("untrusted operator lock")
            yield
        with patch.object(op,"c",self.fake(lock)):
            with self.assertRaises(GateError):
                op.run_locked({"operation":"search_live"})
    def test_normal_path_preserved(self):
        with patch.object(op,"c",self.fake(contextlib.nullcontext)),patch.object(op,"preflight"),patch.object(op,"search_live",return_value={"status":"ok"}) as search:
            row={"operation":"search_live"}
            self.assertEqual(op.run_locked(row),{"status":"ok"})
            search.assert_called_once_with(row)
