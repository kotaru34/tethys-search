import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tethys_quality.profile_review import TABLES,fingerprint,default_matches,search_summary,onion_summary,classify
from tethys_quality.profile_acceptance import assess_phase

class ProfileReviewTest(unittest.TestCase):
    def tables(self):
        rows={}
        for role,(family,name,policies) in TABLES.items():
            chain_rows=[{"chain":{"family":family,"table":name,"name":k,"hook":k,"policy":v}} for k,v in policies.items()]
            rules=[{"rule":{"family":family,"table":name,"chain":k,"handle":1,
                    "expr":[{"counter":{"packets":1,"bytes":4}},{"accept":None}]}}
                   for k in policies]
            rows[role]={"nftables":[{"metainfo":{"version":"x"}},
                       {"table":{"family":family,"name":name}}]+chain_rows+rules}
        return rows
    def test_counter_churn_ignored_policy_change_detected(self):
        rows=self.tables()
        changed=copy.deepcopy(rows)
        changed["tor"]["nftables"][-1]["rule"]["expr"][0]["counter"]={"packets":20,"bytes":80}
        self.assertEqual(fingerprint(rows),fingerprint(changed))
        changed["tor"]["nftables"][-1]["rule"]["expr"][1]={"drop":None}
        self.assertNotEqual(fingerprint(rows),fingerprint(changed))
        changed["tor"]["nftables"][2]["chain"]["policy"]="accept"
        with self.assertRaises(ValueError):
            fingerprint(changed)
    def test_routes(self):
        row={"dst":"default","gateway":"192.0.2.1","dev":"transit"}
        self.assertTrue(default_matches([row],"192.0.2.1","transit"))
        self.assertFalse(default_matches([row,row],"192.0.2.1","transit"))
        self.assertFalse(default_matches([row],"192.0.2.1","host"))
    def test_provider_and_onion(self):
        self.assertEqual(search_summary({"results":[{"engine":"wikipedia","title":"private"}]}),
                         {"status":"observed","results":1,"attributed":1})
        self.assertEqual(search_summary({"results":[{"engine":"other"}]})["status"],"no_attributed_results")
        self.assertEqual(onion_summary(0,200,b"Tor Project"),"page_observed")
        self.assertEqual(onion_summary(0,302,b""),"redirect_observed")
        self.assertEqual(onion_summary(0,200,b"unrelated"),"probe_unavailable")
        self.assertEqual(onion_summary(22,403,b""),"http_error_received")
    def test_no_packet_claim_or_partial_promotion(self):
        ok={"standard":"distinct_standard","private":"expected_exit","tor":"tor_verified"}
        loss={"standard":"distinct_standard","private":"transport_failed","tor":"proxy_failed"}
        phases=[assess_phase("baseline",ok),assess_phase("loss",loss),assess_phase("recovery",ok)]
        self.assertEqual(classify(phases[:1],{"inventory":True},False),"profile_baseline_observed_external_gates_pending")
        self.assertEqual(classify(phases[:1],{"inventory":True},True),"external_observation_incomplete")
        self.assertEqual(classify(phases,{"inventory":True},True),"external_observation_ready_packet_evidence_pending")
        self.assertEqual(classify(phases,{"inventory":False},True),"profile_review_incomplete")

if __name__=="__main__":
    unittest.main()
