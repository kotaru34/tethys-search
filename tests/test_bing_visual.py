import unittest
from tethys_search.fetch_policy import FetchError
from tethys_evidence import bing_visual as bv

class BingVisualTests(unittest.TestCase):
    def test_binary_part_is_bytes_not_an_encoded_string(self):
        part = bv.binary_part('imageBin', b'abc', 'image.jpg', 'image/jpeg')
        self.assertEqual(part[1], b'abc')
        with self.assertRaises(FetchError):
            bv.binary_part('imageBin', 'abc')
        with self.assertRaises(FetchError):
            bv.binary_part('imageBin', b'x' * 5000000)

    def test_knowledge_request_uses_the_token_as_issued(self):
        name, payload, filename, mime = bv.knowledge_request('bcid_ABCDEFabcdef')
        self.assertEqual(name, 'knowledgeRequest')
        self.assertIn('bcid_ABCDEFabcdef', payload.decode())
        self.assertEqual(mime, 'application/json')
        with self.assertRaises(FetchError):
            bv.knowledge_request('')
        with self.assertRaises(FetchError):
            bv.knowledge_request(None)

    def test_ajax_marker_matches_what_the_page_sends(self):
        url = bv.knowledge_url('skeyABC', 'Reusable Water Bottle')
        self.assertIn('ajaxreq=1', url)
        self.assertIn('form=VSSERP', url)
        without = bv.knowledge_url('skeyABC', 'q', ajax=False)
        self.assertNotIn('ajaxreq', without)
        with self.assertRaises(FetchError):
            bv.knowledge_url('', 'q')

    def test_page_tokens_are_read_from_the_response_not_constructed(self):
        html = 'x bcid=Vf.2uUNLcQKKxTFVmaGbIQZL91rZxxtEIg y skey=kK1yEz1xGBN5MEfqYjB3xEM z'
        token, key = bv.tokens_from_page(html)
        self.assertEqual(token, 'Vf.2uUNLcQKKxTFVmaGbIQZL91rZxxtEIg')
        self.assertEqual(key, 'kK1yEz1xGBN5MEfqYjB3xEM')
        self.assertEqual(bv.tokens_from_page('no tokens here'), (None, None))
        with self.assertRaises(FetchError):
            bv.tokens_from_page(b'bytes are not a page')

    def test_empty_section_is_not_reported_as_a_schema_change(self):
        # Measured shape: the similarity section exists and is empty for this request.
        payload = {'_type': 'ImageKnowledge', 'tags': [{'actions': [{'actionType': 'VisualSearch', 'data': {'value': []}}]}]}
        out = bv.bing_results(payload, 'visual_similarity')
        self.assertEqual(out['status'], 'no_results')
        self.assertEqual(out['empty_sections'], 1)
        self.assertEqual(out['matches'], [])

    def test_error_body_is_an_error_not_a_parse_failure(self):
        payload = {'_type': 'ErrorResponse', 'errors': [{'code': 'InvalidRequest'}]}
        with self.assertRaises(FetchError) as caught:
            bv.bing_results(payload, 'product')
        self.assertEqual(caught.exception.code, 'provider_error_response')

    def test_rows_are_taken_only_from_item_carrying_sections(self):
        payload = {'tags': [{'actions': [{'actionType': 'ShopRelatedSearches', 'data': {'value': [{'displayText': 'Glass bottles', 'webSearchUrl': 'https://www.bing.com/images/search?q=x'}, {'text': 'Real source', 'webSearchUrl': 'https://example.org/page'}]}}]}]}
        out = bv.bing_results(payload, 'product')
        # The provider own host is not reported as a result source.
        self.assertEqual(len(out['matches']), 1)
        row = out['matches'][0]
        self.assertEqual(row['source_url'], 'https://example.org/page')
        self.assertEqual(row['match_type'], 'reference')
        self.assertFalse(row['identity_verified'])

    def test_scope_rejects_bad_input(self):
        with self.assertRaises(FetchError):
            bv.bing_results({'tags': []}, 'unknown_mode')
        with self.assertRaises(FetchError):
            bv.bing_results('not a payload', 'product')
        with self.assertRaises(FetchError):
            bv.search_url('http://example.org/a.jpg')
        url = bv.search_url('https://example.org/a.jpg')
        self.assertIn('view=detailv2', url)

if __name__ == '__main__':
    unittest.main()

    def test_token_is_used_as_issued(self):
        name, payload, filename, mime = bv.knowledge_request('bcid_ABCDEFabcdef')
        self.assertEqual(name, 'knowledgeRequest')
        self.assertIn('bcid_ABCDEFabcdef', payload.decode())
        self.assertEqual(mime, 'application/json')
        with self.assertRaises(FetchError):
            bv.knowledge_request('')

    def test_ajax_marker_matches_what_the_page_sends(self):
        url = bv.knowledge_url('skeyABC', 'q')
        self.assertIn('ajaxreq=1', url)
        self.assertIn('form=VSSERP', url)
        self.assertNotIn('ajaxreq', bv.knowledge_url('skeyABC', 'q', ajax=False))
        with self.assertRaises(FetchError):
            bv.knowledge_url('', 'q')

    def test_tokens_are_read_from_the_response_not_constructed(self):
        html = 'x bcid=Vf.2uUNLcQKKxTFVmaGbIQZL91rZxxtEIg y skey=kK1yEz1xGBN5MEfqYjB3xEM z'
        token, key = bv.tokens_from_page(html)
        self.assertEqual(token, 'Vf.2uUNLcQKKxTFVmaGbIQZL91rZxxtEIg')
        self.assertEqual(key, 'kK1yEz1xGBN5MEfqYjB3xEM')
        self.assertEqual(bv.tokens_from_page('no tokens here'), (None, None))
        with self.assertRaises(FetchError):
            bv.tokens_from_page(b'bytes are not a page')

    def test_empty_section_is_not_reported_as_a_schema_change(self):
        payload = {'_type': 'ImageKnowledge', 'tags': [{'actions': [{'actionType': 'VisualSearch', 'data': {'value': []}}]}]}
        out = bv.bing_results(payload, 'visual_similarity')
        self.assertEqual(out['status'], 'no_results')
        self.assertEqual(out['empty_sections'], 1)
        self.assertEqual(out['matches'], [])

    def test_error_body_is_an_error_not_a_parse_failure(self):
        payload = {'_type': 'ErrorResponse', 'errors': [{'code': 'InvalidRequest'}]}
        with self.assertRaises(FetchError) as caught:
            bv.bing_results(payload, 'product')
        self.assertEqual(caught.exception.code, 'provider_error_response')

    def test_rows_come_only_from_item_carrying_sections(self):
        payload = {'tags': [{'actions': [{'actionType': 'ShopRelatedSearches', 'data': {'value': [{'displayText': 'Glass bottles', 'webSearchUrl': 'https://www.bing.com/images/search?q=x'}, {'text': 'Real source', 'webSearchUrl': 'https://example.org/page'}]}}]}]}
        out = bv.bing_results(payload, 'product')
        # The provider own host is not reported as a result source.
        self.assertEqual(len(out['matches']), 1)
        row = out['matches'][0]
        self.assertEqual(row['source_url'], 'https://example.org/page')
        self.assertEqual(row['match_type'], 'reference')
        self.assertFalse(row['identity_verified'])

    def test_scope_rejects_bad_input(self):
        with self.assertRaises(FetchError):
            bv.bing_results({'tags': []}, 'unknown_mode')
        with self.assertRaises(FetchError):
            bv.bing_results('not a payload', 'product')
        with self.assertRaises(FetchError):
            bv.search_url('http://example.org/a.jpg')
        url = bv.search_url('https://example.org/a.jpg')
        self.assertIn('view=detailv2', url)
        self.assertIn('imgurl=https%3A%2F%2Fexample.org%2Fa.jpg', url)

if __name__ == '__main__':
    unittest.main()

class BingPageTests(unittest.TestCase):
    # Measured live 2026-12-28: the knowledge API returns a genuinely empty similarity
    # section for this fixture, while the rendered detailv2 page carries result rows whose
    # links are opaque /ck/a tokens. These tests cover the page path only.
    def test_rows_are_owned_by_the_block_that_carries_them(self):
        html = '<ul><li class="b_algo"><a class="tilk" href="/ck/a?p=abc&u=a1x&ntb=1"><h2>Real source page</h2></a></li><li class="b_algoReadMore"><a href="/ck/a?p=def&u=a1y">Read more</a></li></ul>'
        out = bv.page_results(html, resolver=lambda u: 'https://example.org/p' + u.split('u=a1')[1][:1])
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['rows_seen'], 2)
        self.assertEqual(len(out['matches']), 2)

    def test_tokens_are_not_decoded_into_a_guess(self):
        html = '<li class="b_algo"><a href="/ck/a?p=abc&u=a1x"><h2>T</h2></a></li>'
        seen = []
        def resolver(url):
            seen.append(url)
            return 'https://example.org/page'
        out = bv.page_results(html, resolver=resolver)
        self.assertEqual(out['matches'][0]['source_url'], 'https://example.org/page')
        self.assertEqual(seen, ['https://www.bing.com/ck/a?p=abc&u=a1x'])
        with self.assertRaises(FetchError):
            bv.resolve_token('https://example.org/not-a-token')
        with self.assertRaises(FetchError):
            bv.resolve_token('/ck/a?x=1', resolver=lambda u: 4)

    def test_a_text_only_interstitial_is_a_challenge_not_insufficient(self):
        out = bv.page_results('<p>Unusual traffic for this computer</p>')
        self.assertEqual(out['status'], 'challenge')
        self.assertTrue(out['challenge'])

    def test_page_without_rows_is_not_claimed(self):
        out = bv.page_results('<html><body><p>nothing</p></body></html>')
        self.assertEqual(out['status'], 'insufficient')
        self.assertEqual(out['matches'], [])
        with self.assertRaises(FetchError):
            bv.page_results(b'bytes are not a page')

class AbsoluteTokenTests(unittest.TestCase):
    def test_the_absolute_token_form_the_page_sends_is_accepted(self):
        # Measured live 2026-12-28: the executed page emits the token absolute, not relative.
        html = '<li class="b_algo"><a href="https://www.bing.com/ck/a?p=abc&u=a1x"><h2>T</h2></a></li>'
        out = bv.page_results(html, resolver=lambda u: 'https://example.org/page')
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['matches'][0]['source_url'], 'https://example.org/page')

    def test_a_provider_link_is_not_counted_as_a_source(self):
        # The page path and the API path must apply the same rule. A /ck/a link that the
        # resolver returns unchanged was not decoded, so it is not a source.
        html = '<li class="b_algo"><a href="/ck/a?u=a1&pid=abc"><h2>T</h2></a></li>'
        out = bv.page_results(html, resolver=lambda u: u, max_results=5)
        self.assertEqual(out["status"], "no_results")
        self.assertEqual(out["rows_seen"], 1)
        self.assertEqual(out["matches"], [])
        out2 = bv.page_results(html, resolver=lambda u: "https://shop.example.com/bottle", max_results=5)
        self.assertEqual(out2["status"], "ok")
        self.assertEqual(len(out2["matches"]), 1)

    def test_a_row_that_carries_its_source_is_read_as_given_not_resolved(self):
        # The provider wrote the source as an absolute link inside the block. That is its own
        # statement, so no decoding is needed and none is invented.
        html = '<li class="b_algo"><a href="https://shop.example.com/bottle"><h2>Real source</h2></a></li>'
        called = []
        def resolver(u):
            called.append(u)
            return 'https://never-used.example/'
        out = bv.page_results(html, resolver=resolver, max_results=5)
        self.assertEqual(out['status'], 'ok')
        self.assertEqual(out['matches'][0]['source_url'], 'https://shop.example.com/bottle')
        self.assertEqual(called, [])  # a given link is not sent through the resolver

    def test_a_given_link_to_the_provider_is_still_not_a_source(self):
        html = '<li class="b_algo"><a href="https://www.bing.com/ck/a?u=a1"><h2>T</h2></a></li>'
        out = bv.page_results(html, resolver=lambda u: u, max_results=5)
        self.assertEqual(out['matches'], [])
