import copy
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from build_owui_simple_tool import build
from update_owui_simple_tool import update, FUNCTIONS, TOOL_PATH

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.content,_=build()
        self.before={"id":"tethys_search","name":"Tethys Search","user_id":"owner",
                     "content":self.content.replace("version: 0.9.3","version: 0.9.1",1),
                     "meta":{"description":"existing"},"write_access":True,"is_active":True,
                     "access_grants":[{"permission":"read","principal_id":"fixture"}],
                     "specs":[{"name":name} for name in sorted(FUNCTIONS)]}
        self.row=copy.deepcopy(self.before)
        self.writes=[]
    def api(self,port,path,token=None,body=None):
        if path=="/api/version":
            return {"version":"0.14.0"}
        if path==TOOL_PATH:
            return copy.deepcopy(self.row)
        self.assertEqual(path,TOOL_PATH+"/update")
        self.writes.append(body)
        self.row.update(body)
        return copy.deepcopy(self.row)
    def test_existing_same_id_update_and_idempotence(self):
        self.assertEqual(update(3000,"fixture",self.content,api=self.api)["status"],"owui_tool_updated")
        self.assertEqual(len(self.writes),1)
        self.assertEqual(self.writes[0]["meta"],self.before["meta"])
        self.assertNotIn("access_grants",self.writes[0])
        self.assertEqual(self.row["access_grants"],self.before["access_grants"])
        update(3000,"fixture",self.content,api=self.api)
        self.assertEqual(len(self.writes),1)
    def test_receipt_uses_actual_stored_source_digest(self):
        def formatted(port,path,token=None,body=None):
            row=self.api(port,path,token,body)
            if path==TOOL_PATH+"/update":
                self.row["content"]+="\n"
            return row
        receipt=update(3000,"fixture",self.content,api=formatted)
        self.assertEqual(receipt["source_sha256"],hashlib.sha256(self.row["content"].encode()).hexdigest())

    def test_refuse_unrelated_tool(self):
        self.row["content"]="class Tools: pass"
        with self.assertRaisesRegex(ValueError,"existing_tool_preflight"):
            update(3000,"fixture",self.content,api=self.api)
        self.assertEqual(self.writes,[])
    def test_bad_verification_is_not_success(self):
        def changed(port,path,token=None,body=None):
            row=self.api(port,path,token,body)
            if path==TOOL_PATH+"/update":
                self.row["specs"]=[]
            return row
        with self.assertRaisesRegex(ValueError,"registry_verification_failed"):
            update(3000,"fixture",self.content,api=changed)

