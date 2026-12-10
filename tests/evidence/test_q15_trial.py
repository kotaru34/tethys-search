import unittest
from tethys_quality.extended_trial import category_probe,cache_probe,visual_summary
from tethys_quality.extended import EXTENDED

class Q15TrialTests(unittest.TestCase):
    def test_refused_engine_not_reused(self):
        calls=[]
        def assess(request,case,pool,**kwargs):
            calls.append(pool)
            return {"status":"partial","blocked_engines":[pool[0]] if pool else [],
                    "native_top5":[{"title":"not published","host":"secret.example"}]}
        r=category_probe(None,{e for p in EXTENDED.values() for e in p},assess_fn=assess,sleep=lambda _:None)
        self.assertNotIn(calls[0][0],calls[1])
        self.assertNotIn("not published",str(r))
        self.assertEqual(len(r["categories"]),4)
    def test_cache_window_and_scope(self):
        budget={"remaining":5}
        def model(row,chat):
            if chat=="other_fixture":
                return {"status":"insufficient","error":"snapshot_expired"}
            if "offset" not in row:
                return {"status":"ok","next_offset":1000,"snapshot_chars":70000,"retrieved_at":"time","budget":budget}
            return {"status":"ok","cache_hit":True,"offset":row["offset"],"retrieved_at":"time","budget":budget,"markdown":"x"}
        r=cache_probe(model)
        self.assertTrue(r["cache_observed"])
        self.assertTrue(r["past_old_limit"])
        self.assertTrue(r["cross_chat_isolated"])
        self.assertNotIn("markdown",str(r))
    def test_no_store_does_not_repeat(self):
        calls=[]
        def model(row,chat):
            calls.append(row)
            return {"status":"ok","cache_ttl_seconds":0,"continuation_unavailable":"origin_freshness_or_cache_budget"}
        self.assertFalse(cache_probe(model)["cache_observed"])
        self.assertEqual(len(calls),1)
    def test_visual_receipt_does_not_expose_links(self):
        r=visual_summary({"status":"ok","matches":[{"source_url":"https://private.example/path",
            "evidence":[{"provider_similarity_percent":96}]}],"providers":[{"provider":"iqdb","status":"ok","http_status":200}]})
        self.assertEqual(r["provider_similarity_percent"]["max"],96)
        self.assertEqual(r["provider_similarity_percent"]["above_90"],1)
        self.assertFalse(r["identity_verified"])
        self.assertNotIn("private.example",str(r))
