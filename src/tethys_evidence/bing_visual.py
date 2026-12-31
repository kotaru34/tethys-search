import base64, json, re
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit
from tethys_search.fetch_policy import FetchError, target
from .visual_normalize import clean_text, result_row

MAX_BYTES = 4 * 1024 * 1024
MAX_ITEMS = 60
MAX_HTML = 4 * 1024 * 1024
MAX_TITLE = 300
MAX_TOKEN = 512
ACTION_KINDS = {'VisualSearch': 'visual_similarity', 'SimilarProducts': 'product', 'ProductVisualSearch': 'product', 'PagesIncluding': 'duplicate', 'ImageById': 'duplicate', 'RelatedSearches': 'related_search', 'ShopRelatedSearches': 'related_search'}
VALID_MODES = ('duplicate', 'visual_similarity', 'product')
SOURCE_KEYS = ("hostPageUrl", "pageUrl", "sourceUrl", "webSearchUrl", "url")
TITLE_KEYS = ("title", "name", "displayText", "text")
EXCLUDED_HOSTS = ("bing.com", "microsoft.com", "msftauth.net", "bing.net")
KNOWLEDGE_PATH = "/images/api/custom/knowledge"
SEARCH_PATH = "/images/search"
UPLOAD_PATH = "/images/kblob"
AJAX_FLAG = "ajaxreq"
TOKEN_PATTERN = "bcid=[A-Za-z0-9._-]{8,120}"
SESSION_KEY_PATTERN = "skey=[A-Za-z0-9_-]{8,64}"


def binary_part(name, value, filename=None, mime=None):
    # A binary part is sent as bytes, never as an encoded string field.
    if not isinstance(value, bytes):
        raise FetchError('multipart_part_shape')
    if len(value) > MAX_BYTES:
        raise FetchError('upload_budget')
    return (name, value, filename, mime)


def knowledge_request(token):
    if not isinstance(token, str) or not token:
        raise FetchError('visual_token_shape')
    payload = json.dumps({'imageInfo': {'imageInsightsToken': token, 'source': 'Gallery'}},
                         separators=(',', ':')).encode()
    return ('knowledgeRequest', payload, None, 'application/json')


def knowledge_url(session_key, query, ajax=True):
    # The provider answers with items only when the request carries the ajax marker, which is
    # what the page itself sends.
    if not isinstance(session_key, str) or not session_key:
        raise FetchError('visual_session_key')
    params = [('nbl', '1'), ('form', 'VSSERP'), ('skey', session_key), ('q', query)]
    if ajax:
        params.append((AJAX_FLAG, '1'))
    return 'https://www.bing.com' + KNOWLEDGE_PATH + '?' + urlencode(params)


def search_url(image_url, market='en-us'):
    if not isinstance(image_url, str) or not image_url.startswith('https://'):
        raise FetchError('image_url_required')
    return 'https://www.bing.com' + SEARCH_PATH + '?' + urlencode(
        {'view': 'detailv2', 'iss': 'sbi', 'imgurl': image_url, 'mkt': market})


def tokens_from_page(html):
    # Both values come from what the page returned, never constructed.
    if not isinstance(html, str):
        raise FetchError('page_shape')
    token = re.search(TOKEN_PATTERN, html)
    key = re.search(SESSION_KEY_PATTERN, html)
    first = token.group(0).split('=', 1)[1] if token else None
    second = key.group(0).split('=', 1)[1] if key else None
    return first, second


def bing_results(payload, mode):
    if not isinstance(payload, dict):
        raise FetchError('visual_schema_changed')
    if payload.get('_type') == 'ErrorResponse':
        # An error body is an error, not a changed schema.
        raise FetchError('provider_error_response')
    if mode not in VALID_MODES:
        raise FetchError('invalid_visual_mode')
    matches = []
    malformed = 0
    empty_sections = 0
    seen = set()
    for tag in (payload.get('tags') or [])[:MAX_ITEMS]:
        if not isinstance(tag, dict):
            malformed += 1
            continue
        for action in (tag.get('actions') or [])[:MAX_ITEMS]:
            if not isinstance(action, dict):
                malformed += 1
                continue
            kind = ACTION_KINDS.get(action.get('actionType'))
            if kind is None:
                continue
            data = action.get('data')
            values = data.get('value') if isinstance(data, dict) else None
            if not isinstance(values, list):
                malformed += 1
                continue
            if not values:
                # An empty section is reported as empty, not as a parse failure.
                empty_sections += 1
                continue
            for rank, item in enumerate(values[:MAX_ITEMS], 1):
                if not isinstance(item, dict):
                    malformed += 1
                    continue
                url = None
                for key in SOURCE_KEYS:
                    candidate = item.get(key)
                    if isinstance(candidate, str) and candidate.startswith('https://'):
                        host = candidate.split('/')[2] if '/' in candidate else candidate
                        if not any(host == h or host.endswith('.' + h) for h in EXCLUDED_HOSTS):
                            url = candidate
                            break
                title = None
                for key in TITLE_KEYS:
                    if isinstance(item.get(key), str) and item.get(key):
                        title = item.get(key)
                        break
                if not url or not title or url in seen:
                    continue
                seen.add(url)
                row = result_row('bing_visual', kind if kind == mode else 'reference', rank,
                                 url, title, item.get('description', ''))
                if row:
                    matches.append(row)
    if matches:
        status = 'ok'
    elif empty_sections:
        status = 'no_results'
    elif malformed:
        status = 'visual_schema_changed'
    else:
        status = 'no_results'
    return {'status': status, 'provider': 'bing_visual', 'matches': matches,
            'empty_sections': empty_sections, 'unparsed_items': malformed}


# Measured 2026-12-28 on the same fixture: the knowledge API answers with a genuinely empty
# VisualSearch section, while the rendered detailv2 page carries result rows. On the executed
# page the result links are opaque /ck/a tokens with a base64 u= value, never plain hrefs, so
# href scraping finds nothing. Row ownership is per block, and a token is read as issued or
# resolved through an injectable resolver, never guessed.
MAX_ROWS = 60
TOKEN_PREFIXES = ('/ck/a', 'https://www.bing.com/ck/a', 'http://www.bing.com/ck/a')
CHALLENGE_MARKERS = ('captcha', 'unusual traffic', 'are you a robot')


class VisualPageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.challenge = False
        self.current = None
        self.in_row = False
        self.title_depth = None
        self.stack = []

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)
        a = dict(attrs)
        low = (a.get('class') or '').lower()
        if tag == 'li' and 'b_algo' in low:
            self.in_row = True
            self.current = {'token': None, 'url': None, 'title': ''}
        if tag == 'a' and self.in_row and self.current is not None:
            href = a.get('href') or ''
            if any(href.startswith(p) for p in TOKEN_PREFIXES):
                self.current['token'] = href[:MAX_TOKEN]
                self.title_depth = len(self.stack)
            elif href.startswith('https://'):
                # A row whose link the provider wrote as an absolute URL already carries its
                # source. It is read as given, never decoded into a guess.
                self.current['url'] = href[:4096]
                self.title_depth = len(self.stack)
        if any(m in (a.get('class') or '').lower() for m in CHALLENGE_MARKERS):
            self.challenge = True

    def handle_data(self, data):
        text = data.casefold()
        if any(m in text for m in CHALLENGE_MARKERS):
            self.challenge = True
        if self.current is None or self.title_depth is None:
            return
        if not self.current['title']:
            self.current['title'] = clean_text(data, MAX_TITLE)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            return
        self.stack.pop()
        if self.title_depth is not None and len(self.stack) < self.title_depth:
            self.title_depth = None
        if tag == 'li' and self.in_row:
            if self.current is not None and (self.current.get('token') or self.current.get('url')):
                self.rows.append(self.current)
            self.current = None
            self.in_row = False

    def close_and_collect(self):
        if self.current is not None and (self.current.get('token') or self.current.get('url')):
            self.rows.append(self.current)
        return self.rows


def resolve_token(token, profile='standard', resolver=None):
    # A provider token is opaque. It is decoded by asking the provider, never guessed.
    if not isinstance(token, str) or not any(token.startswith(p) for p in TOKEN_PREFIXES):
        raise FetchError('visual_token_shape')
    if len(token) > MAX_TOKEN:
        raise FetchError('visual_budget')
    url = token if token.startswith('https://') else 'https://www.bing.com' + token
    if resolver is None:
        return target(url, profile).url
    value = resolver(url)
    if not isinstance(value, str):
        raise FetchError('visual_resolver_shape')
    return target(value, profile).url


def page_results(html, profile='standard', resolver=None, max_results=20):
    if not isinstance(html, str):
        raise FetchError('page_shape')
    if len(html) > MAX_HTML:
        raise FetchError('page_budget')
    parser = VisualPageParser()
    parser.feed(html)
    blocks = parser.close_and_collect()
    matches = []
    seen = set()
    for rank, block in enumerate(blocks[:max_results], 1):
        title = clean_text(block.get('title'), MAX_TITLE)
        if not title:
            continue
        # A block that already carries its source is read as given; only an opaque token is
        # decoded, by asking the provider through the same session.
        given = block.get('url')
        if given:
            url = given
        else:
            try:
                url = resolve_token(block['token'], profile, resolver)
            except FetchError:
                continue
        # A token that comes back unchanged was not decoded, and a link to the provider's own
        # page is not a source. Both stay as tokens, never counted as results - the same rule
        # the API path applies through EXCLUDED_HOSTS.
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        token = block.get('token')
        # A token that comes back unchanged was not decoded, and a link to the provider's own
        # page is not a source. Both stay as tokens, never counted as results - the same rule
        # the API path applies through EXCLUDED_HOSTS.
        if any(host == h or host.endswith("." + h) for h in EXCLUDED_HOSTS):
            continue
        if token is not None and url == (token if token.startswith("https://") else "https://www.bing.com" + token):
            continue
        if url in seen:
            continue
        seen.add(url)
        row = result_row('bing_visual', 'visual_similarity', rank, url, title, '')
        if row:
            matches.append(row)
    if matches:
        status = 'ok'
    elif parser.challenge:
        status = 'challenge'
    elif not blocks:
        status = 'insufficient'
    else:
        status = 'no_results'
    return {'status': status, 'provider': 'bing_visual', 'matches': matches,
            'rows_seen': len(blocks), 'tokens_seen': len(blocks), 'challenge': parser.challenge,
            'unresolved_tokens': len(blocks) - len(matches)}
