import json
import unittest
from tethys_quality.policy import EXTENDED_POOLS,POOLS,production_settings,extended_production_settings,installed_video_pool,installed_extended_pool,fields
from tethys_quality.api import execute
from tethys_remote.search_web import prepare
from tethys_evidence.gateway_contract import Principal,AttachmentVault,plan,ContractError

class Q17Tests(unittest.TestCase):
    def test_baseline_and_exact_new_policy(self):
        old=production_settings(["sepiasearch"])
        new=extended_production_settings(["sepiasearch"])
        self.assertEqual(installed_video_pool(old),installed_video_pool(new))
        for cat,pool in EXTENDED_POOLS.items():
            self.assertEqual(installed_extended_pool(new,cat),pool)
            with self.assertRaises(ValueError):
                installed_extended_pool(old,cat)
        rows={r["name"]:r for r in new["engines"]}
        self.assertTrue(rows["arxiv"]["disabled"])
        self.assertTrue(rows["duckduckgo news"]["disabled"])
        self.assertFalse(rows["packagist"]["disabled"])
        self.assertNotIn("pypi",rows)
        self.assertIn("it",rows["stackoverflow"]["categories"])
        self.assertEqual(new["server"],old["server"])
        self.assertEqual(new["search"],old["search"])
        self.assertEqual(fields("FreeBSD","standard")["engines"],",".join(POOLS["standard"]))
        new["server"]["image_proxy"]=True
        with self.assertRaises(ValueError):
            installed_video_pool(new)
    def test_api_pools_and_foreign_results(self):
        for cat,pool in EXTENDED_POOLS.items():
            def request(path,params,timeout):
                self.assertEqual(params["engines"],",".join(pool))
                return 200,"application/json",json.dumps({"results":[{"url":"https://example.org/a","title":"fixture","content":"fixture","engine":pool[0]},{"url":"https://example.org/b","title":"foreign","engine":"google"}],"unresponsive_engines":[]}).encode()
            r=execute(request,{"operation":"search","category":cat,"query":"fixture"})
            self.assertEqual(len(r["results"]),1)
            self.assertEqual(r["foreign_rows"],1)
            row={"operation":"search","profile":"standard","category":cat,"query":"fixture"}
            self.assertEqual(plan(row,Principal("u","c"),AttachmentVault())["category"],cat)
            self.assertEqual(prepare(row)["category"],cat)
            with self.assertRaises(ContractError):
                plan(row|{"operation":"quick_lookup"},Principal("u","c"),AttachmentVault())
            with self.assertRaises(ValueError):
                prepare(row|{"operation":"quick_lookup"})
            self.assertEqual(execute(request,row|{"operation":"quick_lookup"})["status"],"invalid_request")
