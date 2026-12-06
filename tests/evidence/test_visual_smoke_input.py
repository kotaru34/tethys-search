import contextlib
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch,Mock

SPEC=importlib.util.spec_from_file_location("visual_smoke",Path(__file__).resolve().parents[2]/"scripts/c006_c007_visual_smoke.py")
smoke=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke)

class VisualSmokeInputTests(unittest.TestCase):
    def test_explicit_local_provider(self):
        for args in ([],["--local-photo-stdin"],["--local-photo-stdin","--public-photo"],
                     ["--local-photo-stdin","--provider","unknown"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                smoke.parse_args(args)
        result=smoke.parse_args(["--local-photo-stdin","--provider","yandex_cbir"])
        self.assertTrue(result.local_photo_stdin)
        self.assertEqual(result.provider,["yandex_cbir"])
        self.assertIsNone(result.crop)
    def test_crop_and_public_compatibility(self):
        args=["--local-photo-stdin","--provider","yandex_cbir","--crop"]
        self.assertEqual(smoke.parse_args(args+["10","20","900","950"]).crop,[10,20,900,950])
        for bad in (["--public-photo","--crop","0","0","1000","1000"],args+["0","0","1001","1000"],args+["10","0","10","1000"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                smoke.parse_args(bad)
        self.assertTrue(smoke.parse_args(["--public-photo"]).public_photo)
    def test_bounded_input(self):
        self.assertEqual(smoke.read_local_photo(io.BytesIO(b"abc")),"YWJj")
        for value in (b"",b"x"*(smoke.MAX_INPUT+1)):
            with self.assertRaisesRegex(ValueError,"local_photo_size"):
                smoke.read_local_photo(io.BytesIO(value))

    def test_failed_admission_never_reads_or_uploads_local_photo(self):
        stream=Mock()
        output=io.StringIO()
        with patch.object(smoke,"ROOT",Path(smoke.__file__).resolve().parents[1]), \
             patch.object(smoke.os,"geteuid",return_value=0), \
             patch.object(smoke.sp,"check_output",return_value="fixture\n"), \
             patch.object(smoke,"verify_c005",return_value=True), \
             patch.object(smoke.sys,"argv",["smoke","--local-photo-stdin","--provider","yandex_cbir"]), \
             patch.object(smoke.sys,"stdin",stream), \
             patch.object(smoke,"invoke",return_value=({"status":"unavailable","error":"unexpected"},1)) as invoke, \
             contextlib.redirect_stdout(output):
            self.assertEqual(smoke.main(),1)
        stream.buffer.read.assert_not_called()
        self.assertEqual(invoke.call_count,3)
        self.assertNotIn("data_b64",output.getvalue())
        self.assertIn("candidate_visual_smoke_failed",output.getvalue())
