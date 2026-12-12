import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_q_quality_trial as trial

class ProductQualityTrialTests(unittest.TestCase):
    def test_evaluate_requires_targets_and_detects_regression(self):
        one={"status":"ok","candidate_evidence":1,"expected_target":True,
             "expected_rank_baseline":1,"expected_rank_candidate":1,"elapsed_ms":500}
        cases={"a":one,"b":one,"ambiguous":{"status":"ok","candidate_evidence":4,"elapsed_ms":1000,
                                             "baseline_status":"ambiguous","candidate_status":"ambiguous"}}
        self.assertTrue(all(trial.evaluate(cases).values()))
        self.assertFalse(trial.evaluate({"a":one})["reference_targets"])
        self.assertFalse(trial.evaluate(cases|{"b":one|{"expected_rank_candidate":2}})["no_observed_target_regression"])
        self.assertFalse(trial.evaluate(cases|{"ambiguous":cases["ambiguous"]|{"candidate_status":"ok"}})["mercury_ambiguity_preserved"])
        self.assertFalse(trial.evaluate(cases|{"b":one|{"baseline_disagreement":True,"candidate_disagreement":False}})["no_numeric_regression"])

        self.assertFalse(trial.evaluate({"a":one,"b":one})["mercury_ambiguity_observed"])
        self.assertFalse(trial.evaluate({"a":one,"b":one})["mercury_ambiguity_preserved"])
