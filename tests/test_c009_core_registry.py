import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

PATH=Path(__file__).resolve().parents[1]/"deploy/open-webui/registry_check.py"
SPEC=importlib.util.spec_from_file_location("registry_check",PATH)
registry=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(registry)

class RegistryCheckTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.db=self.root/"webui.db"
        self.code='"""\ntitle: Tethys Search\nversion: 0.7.0\n"""\nraise RuntimeError("never execute")\n'
        self.expected={"exact":registry.digest(self.code),"normalized":registry.digest(registry.normalized(self.code))}
        props={key:{"type":"string"} for key in registry.FIELDS}
        props["crop"]={"type":"array"}
        props["max_results"]={"type":"integer"}
        props["__user__"]={}
        self.specs=json.dumps([{"name":"search_web","parameters":{"properties":props,"required":["operation"]}}])
        with sqlite3.connect(self.db) as c:
            c.execute("CREATE TABLE tool(id TEXT PRIMARY KEY, content TEXT, specs TEXT, is_active BOOLEAN)")
            c.execute("INSERT INTO tool VALUES(?,?,?,?)",("tethys_search",self.code,self.specs,1))
            c.execute("INSERT INTO tool VALUES(?,?,?,?)",("unrelated","secret","[]",1))
    def update(self, column, value):
        # Only the test writes to a throwaway database.
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE tool SET "+column+"=? WHERE id='tethys_search'",(value,))
    def test_exact_and_no_execution_or_mutation(self):
        before=self.db.read_bytes()
        row=registry.inspect_registry(self.db,self.expected)
        self.assertEqual(row["status"],"registered_source_verified")
        self.assertTrue(all(row["checks"].values()))
        self.assertEqual(before,self.db.read_bytes())
        self.assertNotIn("secret",json.dumps(row))
    def test_editor_newline_only(self):
        self.update("content",self.code.replace("\n","\r\n").rstrip("\r\n"))
        row=registry.inspect_registry(self.db,self.expected)
        self.assertEqual(row["status"],"registered_source_verified")
        self.assertFalse(row["checks"]["exact_source"])
        self.update("content",self.code+"# changed\n")
        self.assertEqual(registry.inspect_registry(self.db,self.expected)["status"],"registry_review_required")
    def test_diagnostics_distinguish_layout_from_code(self):
        expected=self.expected|{"source":self.code}
        self.assertEqual(registry.parse_expected(json.dumps(expected).encode()),expected)
        self.update("content",self.code+"# editor comment\n")
        row=registry.inspect_registry(self.db,expected)
        self.assertEqual(row["status"],"registry_review_required")
        d=row["source_diagnostics"]
        self.assertTrue(d["ast_equivalent"])
        self.assertTrue(d["stored_syntax_valid"])
        self.assertNotIn("editor comment",json.dumps(row))
        self.update("content",self.code.replace("never execute","different code"))
        row=registry.inspect_registry(self.db,expected)
        self.assertFalse(row["source_diagnostics"]["ast_equivalent"])
        self.assertNotIn("different code",json.dumps(row))
        self.update("content",self.code+"\n(")
        self.assertFalse(registry.inspect_registry(self.db,expected)["source_diagnostics"]["stored_syntax_valid"])
        with self.assertRaises(ValueError):
            registry.parse_expected(json.dumps(expected|{"source":"wrong"}).encode())
    def test_old_version_and_disabled_and_stale_spec(self):
        self.update("content",self.code.replace("0.7.0","0.1.0"))
        self.assertFalse(registry.inspect_registry(self.db,self.expected)["checks"]["version_0_7_0"])
        self.update("content",self.code)
        self.update("is_active",0)
        self.assertEqual(registry.inspect_registry(self.db,self.expected)["status"],"registry_review_required")
        self.update("is_active",1)
        specs=json.loads(self.specs)
        specs[0]["parameters"]["properties"].pop("url")
        self.update("specs",json.dumps(specs))
        self.assertFalse(registry.inspect_registry(self.db,self.expected)["checks"]["stored_spec"])
    def test_oversized_and_missing_row(self):
        self.update("content","x"*(registry.LIMIT+1))
        self.assertFalse(registry.inspect_registry(self.db,self.expected)["checks"]["exact_source"])
        with sqlite3.connect(self.db) as c:
            c.execute("DELETE FROM tool WHERE id='tethys_search'")
        self.assertFalse(registry.inspect_registry(self.db,self.expected)["checks"]["registered"])
    def test_nondefault_database_never_falls_back(self):
        self.assertEqual(registry.database_path({},self.root),self.db)
        self.assertEqual(registry.database_path({"DATABASE_URL":"sqlite:///"+str(self.db)},self.root),self.db)
        for env in ({"DATABASE_URL":"postgresql://example"}, {"DATABASE_TYPE":"sqlite+sqlcipher"},
                    {"DATABASE_HOST":"example"}, {"DATABASE_URL":""},{"DATA_DIR":"/other"}):
            with self.assertRaises(ValueError):
                registry.database_path(env,self.root)
    def test_wal_reads_latest_committed_state(self):
        with sqlite3.connect(self.db) as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("UPDATE tool SET is_active=0 WHERE id='tethys_search'")
            c.commit()
            self.assertFalse(registry.inspect_registry(self.db,self.expected)["checks"]["active"])

if __name__=="__main__":
    unittest.main()
