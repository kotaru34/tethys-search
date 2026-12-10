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
