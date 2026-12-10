import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("native_update",ROOT/"deploy/open-webui/native_update.py")
u=importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)

class NativeUpdateTests(unittest.TestCase):
    def test_backup_is_private_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"backup"
            u.save_private(p,{"content":"old"})
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            self.assertEqual(u.load_private(p),{"content":"old"})
            with self.assertRaises(FileExistsError):
                u.save_private(p,{"content":"overwritten"})
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                u.load_private(p)
    def test_access_fingerprint_tracks_grants_not_code(self):
        x=SimpleNamespace(id="tethys_search",user_id="owner",name="Tethys Search",is_active=True,created_at=1,access_grants=[],content="old")
        before=u.protected(x)
        x.content="new"
        self.assertEqual(u.protected(x),before)
        x.is_active=False
        self.assertNotEqual(u.protected(x),before)

class HistoricalCatalogTests(unittest.TestCase):
    def test_exact_hashes_and_newline_only(self):
        import sys
        from unittest.mock import patch
        sys.path.insert(0,str(ROOT/"scripts"))
        import c006_c007_owui_update as host
        code="from utils import fixture\n"
        normalized="from open_webui.utils import fixture"
        with patch.object(host,"git",return_value="a"*40+"\n"),patch.object(host,"historical_source",return_value=code):
            result=host.historical_hashes()
        self.assertIn(u.digest(normalized),result)
        self.assertIn(u.digest(normalized+"\n"),result)
        self.assertNotIn(u.digest(normalized+"\n# local edit\n"),result)

class EditorFormatTests(unittest.TestCase):
    def test_exact_pinned_editor_format_only(self):
        try:
            import black
        except ImportError:
            self.skipTest("pinned formatter CI step")
        prior={"revision":"b7003c134e6ac0da90e993f277ce5267d166c4cd","source":"def example():\n    return( 1+2 )\n"}
        want=black.format_str(prior["source"],mode=black.Mode())
        hashes=u.formatted_prior_hashes(prior,lambda x:x)
        self.assertIn(u.digest(want),hashes)
        self.assertNotIn(u.digest(want.replace("1 + 2","1 + 3")),hashes)
        with self.assertRaises(ValueError):
            u.formatted_prior_hashes(prior|{"revision":"a"*40},lambda x:x)

class LookupSmokeTests(unittest.TestCase):
    def test_ambiguity_with_attributed_evidence_is_valid_retrieval(self):
        spec=importlib.util.spec_from_file_location("native_smoke",ROOT/"deploy/open-webui/native_smoke.py")
        smoke=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(smoke)
        evidence=[{"url":"https://example.org/ref","excerpt":"Public reference excerpt"}]
        for status in ("ok","partial","ambiguous"):
            self.assertTrue(smoke.lookup_smoke_ok({"status":status,"evidence":evidence}))
        for result in ({"status":"blocked","evidence":evidence},
                       {"status":"ambiguous","evidence":[]},
                       {"status":"ambiguous","evidence":[{"url":"file:///tmp/x","excerpt":"bad"}]},
                       {"status":"partial","evidence":evidence,"evidence_quality":"leads_only"},
                       {"status":"ok","evidence":[{"url":"https://example.org","excerpt":""}]}):
            self.assertFalse(smoke.lookup_smoke_ok(result))
