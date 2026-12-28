import unittest
from tethys_search.fetch_policy import FetchError
from tethys_evidence.lens import LensParser, normalize, page_path, parse_page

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

class GateOverProducedResults(unittest.TestCase):
    def test_a_page_that_produced_cards_is_not_read_as_a_gate(self):
        # Measured live 2026-12-28: a page with 60 result cards also carried the word robot.
        # A gate must never be claimed over an answer.
        raw = b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="https://example.com/item"><div class="Yt787">Sample</div></a></div><p>Are you a robot?</p>'
        page = parse_page(raw)
        self.assertEqual(len(page.rows), 1)

    def test_an_empty_shell_with_a_gate_phrase_is_a_gate(self):
        # parse_page raises on an empty gate shell, so the flag is read through the parser,
        # which is what the measurement path uses.
        with self.assertRaises(FetchError) as caught:
            parse_page(b'<p>Please click here if the page does not load</p>')
        self.assertEqual(caught.exception.code, 'provider_challenge')

class LensTokenResolution(unittest.TestCase):
    # Measured live 2026-12-28: an executed page exposes result links as opaque /goto
    # tokens. href scraping finds nothing even when 60 cards are present, so the token
    # must be resolved by asking the provider, never guessed.
    def test_token_is_resolved_through_the_provider_not_decoded_into_a_guess(self):
        seen = []
        def resolver(url):
            seen.append(url)
            return 'https://example.org/page'
        page = parse_page(b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=abc"><div class="Yt787">Real card</div></a></div>')
        out = normalize(page, 'visual_similarity', True, resolver=resolver)
        self.assertEqual(out['matches'][0]['source_url'], 'https://example.org/page')
        self.assertEqual(seen, ['https://www.google.com/goto?url=abc'])

    def test_a_resolver_failure_leaves_the_row_unresolved_not_guessed(self):
        def resolver(url):
            raise FetchError('visual_token_shape')
        page = parse_page(b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=abc"><div class="Yt787">Real card</div></a></div>')
        out = normalize(page, 'visual_similarity', True, resolver=resolver)
        self.assertEqual(out['matches'], [])
        self.assertEqual(len(out['image_hints']), 1)
        self.assertEqual(out['status'], 'partial')

    def test_plain_href_rows_are_not_affected_by_the_token_path(self):
        page = parse_page(b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="https://example.com/item"><div class="Yt787">Sample</div></a></div>')
        out = normalize(page, 'visual_similarity', True, resolver=lambda u: 'https://example.org/other')
        self.assertEqual(out['matches'][0]['source_url'], 'https://example.com/item')

class LensPagePath(unittest.TestCase):
    def test_the_page_path_reads_cards_and_resolves_tokens(self):
        seen = []
        def resolver(url):
            seen.append(url)
            return 'https://example.org/page'
        html = '<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=abc"><div class="Yt787">Real card</div></a></div>'
        out = page_path('https://www.google.com/search?vsrid=x', html, resolver)
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(len(out['matches']), 1)
        self.assertEqual(out['matches'][0]['source_url'], 'https://example.org/page')
        self.assertEqual(seen, ['https://www.google.com/goto?url=abc'])

    def test_a_shell_with_no_cards_is_reported_as_a_gate_not_as_data(self):
        out = page_path('https://www.google.com/search?vsrid=x', '<p>Please click here if the page does not load</p>', lambda u: 'https://example.org/x')
        # A gate is reported as a gate; the caller decides whether to pass it.
        self.assertEqual(out['status'], 'partial')

class LensPagePath(unittest.TestCase):
    def test_the_page_path_reads_cards_and_resolves_tokens(self):
        seen = []
        def resolver(url):
            seen.append(url)
            return 'https://example.org/page'
        html = '<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=abc"><div class="Yt787">Real card</div></a></div>'
        out = page_path('https://www.google.com/search?vsrid=x', html, resolver)
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(len(out['matches']), 1)
        self.assertEqual(out['matches'][0]['source_url'], 'https://example.org/page')
        self.assertEqual(seen, ['https://www.google.com/goto?url=abc'])

    def test_a_shell_with_no_cards_is_not_reported_as_data(self):
        # A gate is reported as a gate; the caller decides whether to pass it.
        with self.assertRaises(FetchError) as caught:
            page_path('https://www.google.com/search?vsrid=x', '<p>Please click here if the page does not load</p>', lambda u: 'https://example.org/x')
        self.assertEqual(caught.exception.code, 'provider_challenge')
