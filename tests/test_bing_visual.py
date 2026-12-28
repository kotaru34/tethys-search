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
