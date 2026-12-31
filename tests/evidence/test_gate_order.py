# The order is what is tested: the gate is answered, then the page is read. A token appears only
# after the click, so a fixture that reports it before the click proves nothing. No browser, no
# network.

import unittest

from tethys_search.fetch_policy import FetchError
from tethys_evidence import visual_path as vp


class Frame:
    def __init__(self):
        self.clicked = False

    def locator(self, selector):
        frame = self
        if selector in vp.GATE_SELECTORS:
            return type("G", (), {"count": lambda self: 1,
                                  "first": type("K", (), {"click": lambda self, timeout=None: setattr(frame, "clicked", True)})()})()
        if selector == vp.TOKEN_FIELD:
            return type("T", (), {"count": lambda self: 1,
                                  "first": type("V", (), {"input_value": lambda self: "token-after-click" if frame.clicked else ""})()})()
        return type("N", (), {"count": lambda self: 0})()


CARDS = ('<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=https%3A%2F%2Fshop.example.com%2Fbottle">'
         '<span class="Yt787">Bottle</span></a></div>')
CHALLENGE_ONLY = '<div class="challenge">unusual traffic</div>'


class GateOrderTests(unittest.TestCase):
    def test_a_token_is_read_after_the_click_not_before_it(self):
        frame = Frame()
        gate, token = frame.locator("#recaptcha-anchor"), frame.locator(vp.TOKEN_FIELD)
        self.assertEqual(token.first.input_value(), "")
        gate.first.click()
        self.assertTrue(frame.clicked)
        self.assertEqual(token.first.input_value(), "token-after-click")

    def test_answer_gate_reports_only_an_answered_page(self):
        frame = Frame()
        self.assertFalse(getattr(frame, "clicked", False))
        self.assertTrue(vp.answer_gate(type("P", (), {"frames": [frame]})(), attempts=1))

    def test_a_page_that_cannot_be_answered_is_not_claimed_as_answered(self):
        empty = type("F", (), {"locator": lambda self, s: type("N", (), {"count": lambda self: 0})()})()
        self.assertFalse(vp.answer_gate(type("P", (), {"frames": [empty]})(), attempts=1))

    def test_reading_before_answering_loses_results_the_page_already_had(self):
        try:
            vp.parse("google_lens", CHALLENGE_ONLY, lambda t: t, "standard")
            self.fail("expected the challenge to be raised")
        except FetchError as exc:
            self.assertEqual(exc.code, "provider_challenge")
        frame = Frame()
        self.assertTrue(vp.answer_gate(type("P", (), {"frames": [frame]}), attempts=1))
        # A page with no verified tab is reported as partial, not ok; that is the existing rule.
        # What matters here is that rows survive the order change.
        # A token is an opaque provider value; the resolver decodes it through the same path.
        # A fixture that returns the token unchanged is not a resolver, so no source URL can be
        # produced from it and nothing is counted as a row.
        out = vp.parse("google_lens", CARDS, lambda t: "https://shop.example.com/bottle", "standard")
        self.assertIn(out["status"], ("ok", "partial"))
        self.assertEqual(len(out["matches"]), 1)

if __name__ == "__main__":
    unittest.main()

class UploadRequestTests(unittest.TestCase):
    """The request the UI sends carries bytes and no address. A local file path is not a provider
    address, and the upload form was measured to answer 500 with no token on this build, so no
    row can come from it. The result says there is no path; it does not blame the provider."""
    def test_bytes_without_an_address_are_not_sent_as_a_provider_address(self):
        out = vp.rows_for_provider("google_lens", None, interfaces=["lo", "ens18"])
        self.assertEqual(out["error"], "no_provider_address_for_upload")
        self.assertEqual(out["matches"], [])
        self.assertEqual(out["document_by"], "none")

if __name__ == "__main__":
    unittest.main()
