import os
from pathlib import Path
import tempfile
import unittest
from io import BytesIO
from pypdf import PdfReader

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from c006_c007_remote_client_smoke import pdf_fixture,read_secret

class ClientSmokeTests(unittest.TestCase):
    def test_synthetic_pdf(self):
        reader=PdfReader(BytesIO(pdf_fixture()),strict=True)
        self.assertEqual(len(reader.pages),1)
        self.assertIn("Tethys remote fixture",reader.pages[0].extract_text())
    def test_file_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"secret"
            p.write_text("x"*40+"\n")
            p.chmod(0o600)
            self.assertEqual(read_secret(p),"x"*40)
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                read_secret(p)
            link=Path(d)/"link"
            link.symlink_to(p)
            with self.assertRaises(OSError):
                read_secret(link)
