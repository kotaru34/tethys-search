# Offline tests. A single observation must not name a cause.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tethys_quality.shape import cause_shape


class ShapeTests(unittest.TestCase):
    def test_single_refusal_does_not_name_a_cause(self):
        shape, action, outcome = cause_shape({'outcome': 'rate_limited', 'observations': 1})
        self.assertEqual(shape, 'unattributed')
        self.assertEqual(action, 'quarantine only')
        self.assertEqual(cause_shape({'outcome': 'rate_limited', 'observations': 3})[0], 'volume-shaped')
        self.assertEqual(cause_shape({'outcome': 'rate_limited', 'retry_after': '120', 'observations': 1})[0], 'volume-shaped')

    def test_denied_needs_a_client_comparison_on_the_same_exit(self):
        self.assertEqual(cause_shape({'outcome': 'access_denied', 'observations': 9})[0], 'unattributed')
        self.assertEqual(cause_shape({'outcome': 'access_denied', 'observations': 2, 'same_exit': True,
                                     'signals': ['client_differs']})[0], 'client-shaped')
        self.assertEqual(cause_shape({'outcome': 'access_denied', 'observations': 5, 'same_exit': False,
                                     'signals': ['client_differs']})[0], 'unattributed')

    def test_executable_gate_is_the_only_shape_with_an_action(self):
        self.assertEqual(cause_shape({'outcome': 'challenge', 'signals': ['challenge_gate']})[1], 'executable')
        self.assertEqual(cause_shape({'outcome': 'insufficient', 'signals': ['no_content_shell']})[1], 'executable')
        self.assertEqual(cause_shape({'outcome': 'challenge', 'signals': []})[1], 'no action claimed')
        self.assertEqual(cause_shape({'outcome': 'parser_error'})[0], 'our-side')
        self.assertEqual(cause_shape({'outcome': 'no_results'})[1], 'not a failure')

    def test_scope_rejects_bad_input(self):
        for bad in (None, 'text', {'outcome': 'maybe'}):
            with self.assertRaises(ValueError):
                cause_shape(bad)


if __name__ == '__main__':
    unittest.main()

class ClientShapeByRepetition(unittest.TestCase):
    def test_a_client_difference_proven_by_repetition_is_executable(self):
        # Same exit, same target, repeated: the plain path was refused state while an
        # executing path on a different client signature produced result rows. The
        # difference follows the client signature, so it is a client shape even though
        # the outcome name is a refusal.
        shape, action, outcome = cause_shape({'outcome': 'provider_error', 'observations': 3,
                                             'same_exit': True, 'signals': ['client_differs']})
        self.assertEqual(shape, 'client-shaped')
        self.assertEqual(action, 'use the path that produced results')

    def test_a_single_observation_still_names_no_cause(self):
        shape, action, outcome = cause_shape({'outcome': 'provider_error', 'observations': 1,
                                             'same_exit': True, 'signals': ['client_differs']})
        # One observation cannot name a cause, whatever signal it carries.
        self.assertEqual(action, 'no cause claimed')
        self.assertNotEqual(shape, 'client-shaped')
