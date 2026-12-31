# Google SERP result extraction from an executed page.
# Measured 2026-12-28 on the same exit and query: plain HTTP, including TLS and HTTP/2
# impersonation, returns a 200 challenge shell with no result blocks. A page that executes
# the challenge returns them, and its result links are opaque tokens, not plain hrefs, so
# href scraping finds nothing even when results are present. Tokens are resolved by asking
# the provider through the same profile path, never guessed.
from html.parser import HTMLParser
from urllib.parse import urlsplit

from tethys_search.fetch_policy import FetchError, target
from .visual_normalize import clean_text, result_row

# The provider's own pages are not sources. A token that resolves back here stays
# unresolved rather than being counted as a result.
PROVIDER_HOSTS = ('google.com', 'translate.goog')

MAX_TITLE = 300
MAX_TOKEN = 512
MAX_HTML = 4 * 1024 * 1024
# A challenge shell is not only a form. Measured 2026-12-28: the same exit can return an
# interstitial with no form action at all, so the text itself is the only signal.
CHALLENGE_MARKERS = ("captcha", "unusual traffic", "are you a robot")


class SerpParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results = []
        self.current = None
        self.challenge = False
        self.tokens = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            loc = (a.get('action') or '').lower()
            if 'captcha' in loc or '/sorry' in loc:  # a form action can be a bare path
                self.challenge = True
        if tag == 'a':
            href = a.get('href') or ''
            if href.startswith('/goto') or href.startswith('/url'):
                self.current = {'token': href[:MAX_TOKEN], 'title': '', 'cite': None}
                self.tokens += 1
        elif tag == 'cite' and self.current is not None:
            self.current['cite'] = ''

    def handle_data(self, data):
        low = data.casefold()
        if any(m in low for m in CHALLENGE_MARKERS):
            self.challenge = True
        if self.current is None:
            return
        text = clean_text(data, MAX_TITLE)
        if not text:
            return
        if self.current.get('cite') is not None:
            self.current['cite'] = self.current['cite'] + text
        elif not self.current['title']:
            self.current['title'] = text

    def handle_endtag(self, tag):
        if tag == 'a' and self.current is not None and self.current.get('token'):
            self.results.append(self.current)
            self.current = None

    def close_and_collect(self):
        if self.current is not None and self.current.get('token'):
            self.results.append(self.current)
        return self.results


def resolve_token(token, profile='standard', resolver=None):
    # A token is opaque. It is decoded by asking the provider, never guessed.
    if not isinstance(token, str) or not token.startswith(('/goto', '/url')):
        raise FetchError('serp_token_shape')
    if len(token) > MAX_TOKEN:
        raise FetchError('serp_budget')
    url = 'https://www.google.com' + token
    if resolver is None:
        return target(url, profile).url
    value = resolver(url)
    if not isinstance(value, str):
        raise FetchError('serp_resolver_shape')
    return target(value, profile).url


def serp_results(body, profile='standard', resolver=None, max_results=20):
    if not isinstance(body, (bytes, str)):
        raise FetchError('serp_shape')
    html = body.decode('utf-8', 'replace') if isinstance(body, bytes) else body
    if len(html) > MAX_HTML:
        raise FetchError('serp_budget')
    parser = SerpParser()
    parser.feed(html)
    blocks = parser.close_and_collect()
    matches = []
    seen = set()
    for rank, block in enumerate(blocks[:max_results], 1):
        title = clean_text(block.get('title'), MAX_TITLE)
        if not title:
            continue
        try:
            url = resolve_token(block['token'], profile, resolver)
        except FetchError:
            continue
        # A token that resolves back to the provider is the provider's own page, not a
        # source. It stays unresolved, as a token, rather than being reported as a result.
        host = (urlsplit(url).hostname or '').removeprefix('www.')
        if any(host == h or host.endswith('.' + h) for h in PROVIDER_HOSTS):
            continue
        # The same source can be reached through several tokens on one page. Counted once.
        if url in seen:
            continue
        seen.add(url)
        row = result_row('google_serp', 'serp_result', rank, url, title, block.get('cite') or '')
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
    return {'status': status, 'provider': 'google_serp', 'matches': matches,
            'tokens_seen': parser.tokens, 'challenge': parser.challenge,
            'unresolved_tokens': parser.tokens - len(matches)}
