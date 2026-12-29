import unittest
from tethys_search.fetch_policy import FetchError
from tethys_evidence import bing_visual as bv
from tethys_evidence import google_serp as gs

class SerpTests(unittest.TestCase):
    def test_plain_page_with_no_blocks_is_not_claimed(self):
        out = gs.serp_results("<html><body><p>nothing</p></body></html>")
        self.assertEqual(out['status'], 'insufficient')
        self.assertEqual(out['matches'], [])

    def test_token_blocks_are_read_and_resolved_not_guessed(self):
        html = "<a href=\"/goto?url=abc\"><h3>Storage: ZFS</h3></a><cite>pve.proxmox.com</cite>"
        seen = []
        def resolver(url):
            seen.append(url)
            return 'https://pve.proxmox.com/wiki/Storage:_ZFS'
        out = gs.serp_results(html, resolver=resolver)
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['tokens_seen'], 1)
        row = out['matches'][0]
        self.assertEqual(row['source_url'], 'https://pve.proxmox.com/wiki/Storage:_ZFS')
        self.assertEqual(row['title'], 'Storage: ZFS')
        self.assertEqual(seen, ["https://www.google.com/goto?url=abc"])
        # Without a resolver the token is never decoded into a guess.
        self.assertTrue(gs.resolve_token('/goto?url=abc').startswith('https://www.google.com/goto'))
        with self.assertRaises(FetchError):
            gs.resolve_token('https://example.org/not-a-token')

    def test_challenge_shell_is_reported_as_a_challenge(self):
        out = gs.serp_results("<form action=\"/sorry\"><p>Verify you are human</p></form>")
        self.assertEqual(out['status'], 'challenge')
        self.assertTrue(out['challenge'])

    def test_challenge_shell_without_a_form_is_still_a_challenge(self):
        # Measured live: the same exit returned an interstitial with no form action, only text.
        out = gs.serp_results('<html><body><p>unusual traffic for this computer</p></body></html>')
        self.assertEqual(out['status'], 'challenge')
        self.assertTrue(out['challenge'])

    def test_scope_rejects_bad_input(self):
        for bad in (None, 4, []):
            with self.assertRaises(FetchError):
                gs.serp_results(bad)

if __name__ == '__main__':
    unittest.main()

    def test_a_token_resolving_to_the_provider_is_not_counted_as_a_source(self):
        # The row is a link back to Google's own page (or its translate proxy), so it is not
        # evidence of a source. It stays a token, not a match.
        token = '/goto?url=x'
        def resolver(url):
            return 'https://www.google.com' + token if 'google.com' in url else url
        html = '<div class="g"><a href="/goto?url=x"><h3>Provider page</h3></a></div>'
        out = gs.serp_results(html, resolver=lambda u: 'https://www.google.com/goto?url=x', max_results=5)
        self.assertEqual(out['matches'], [])
        self.assertEqual(out['status'], 'no_results')
        out2 = gs.serp_results(html, resolver=lambda u: 'https://translate.goog/a', max_results=5)
        self.assertEqual(out2['status'], 'no_results')
        out3 = gs.serp_results(html, resolver=lambda u: 'https://pve.proxmox.com/wiki/Storage:_ZFS', max_results=5)
        self.assertEqual(out3['status'], 'ok')
        self.assertEqual(out3['matches'][0]['source_url'], 'https://pve.proxmox.com/wiki/Storage:_ZFS')

    def test_the_same_source_reached_by_several_tokens_is_counted_once(self):
        html = ('<div class="g"><a href="/goto?a"><h3>Storage ZFS</h3></a></div>'
                '<div class="g"><a href="/goto?b"><h3>Storage ZFS again</h3></a></div>')
        out = gs.serp_results(html, resolver=lambda u: 'https://pve.proxmox.com/wiki/Storage:_ZFS',
                              max_results=5)
        self.assertEqual(len(out['matches']), 1)
        self.assertEqual(out['status'], 'ok')
