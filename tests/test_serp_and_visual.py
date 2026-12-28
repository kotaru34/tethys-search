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
