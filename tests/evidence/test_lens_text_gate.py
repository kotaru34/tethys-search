import unittest
from tethys_search.fetch_policy import FetchError
from tethys_evidence.lens import LensParser, parse_page

class LensTextOnlyGate(unittest.TestCase):
    def test_a_shell_with_no_form_action_sets_the_gate_flag(self):
        # Measured live 2026-12-28: the same exit returned an interstitial with no form
        # action at all, only text. Before this change the parser saw no gate.
        parser = LensParser()
        parser.feed('<p>Please click here if the page does not load</p>')
        parser.close()
        self.assertIn('challenge', parser.flags)

    def test_the_gate_is_reported_as_a_gate_not_as_a_changed_schema(self):
        diag = {}
        with self.assertRaises(FetchError) as caught:
            parse_page(b'<html><body><p>Please click here if the page does not load</p></body></html>', diag)
        self.assertEqual(caught.exception.code, 'provider_challenge')
