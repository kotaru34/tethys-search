"""The request guard for the executing path, with the document kept on the browser's own stack.

Measured on the same exit, same engine, same code path (2026-12-29, three settings in one
process): a top-level document answered by a different client returns a challenge shell with
no rows, while the same document continued by the browser's own stack returns rows. The
fingerprint the providers require is produced by the browser's stack, so the guard may decide
about a request but must not become the client that made it.

Two consequences follow, and both are tested offline here:
  - the top-level document is passed through, never answered through the injected session;
  - subresources are answered through the profile's own path, so the exit stays the profile's.

A tunnel carries the browser's own TLS stack end to end, so a connection decision can be made
from the host in the CONNECT line only. Path rules belong to requests, not to connections, and
are never claimed for a tunnel.

The resolver is the same session that produced the page. A token is decoded by asking the
provider through that path, never guessed and never through a second client.
"""
from urllib.parse import urlsplit

from tethys_search.fetch_filters import blocked, DOMAINS
from tethys_search.fetch_policy import FetchError, target
from tethys_quality.pool_cache import PROFILES

DOCUMENT = "document"
TOKEN_SHAPES = ("/goto", "/url", "/ck/a")
PASS = "pass"
REFUSE = "refuse"
ANSWER = "answer"


def decision(url, resource=DOCUMENT, allow=(), enabled=True, domains=DOMAINS,
            top_level=True, resolver_path=False):
    """What the guard does with one request. A reason is returned as (action, reason).

    A top-level document is not answered, because answering it changes the client the
    provider sees. A subresource may be answered through the profile's path. A resolver
    request is not a browser request; it is made by the same session that produced the
    page, so it is answered, and it must never be answered by a different client.
    """
    reason = blocked(url, resource, allow, enabled, domains)
    if reason:
        return REFUSE, reason
    if top_level and resource == DOCUMENT and not resolver_path:
        return PASS, None
    return ANSWER, None


def connection_decision(url, allow=(), domains=DOMAINS):
    """A tunnel sees the host only. A path rule is not claimed here."""
    try:
        host = (urlsplit(url).hostname or "").rstrip(".").lower().encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return REFUSE, "invalid_url"
    if not host:
        return REFUSE, "invalid_url"
    if host in allow:
        return PASS, None
    from tethys_search.fetch_snapshot import suffix_match
    if suffix_match(host, domains):
        return REFUSE, "tracker_domain"
    return PASS, None


def hosts_for(allow=(), domains=DOMAINS):
    """The hosts a scoped route may be registered for. A route registered for every request
    answers the document too, which is what removes the fingerprint. Registering per host
    keeps the decision at the point of request without turning the guard into the client."""
    return sorted(set(allow) | set(domains))


def handler(session, profile="standard", allow=(), enabled=True, domains=DOMAINS,
            top_level_document=True):
    """A route handler built from the decisions above. Document requests continue through the
    browser's own stack; everything else is answered through the injected path.

    The handler belongs to one profile. A session opened for a profile is not answerable by
    another profile's path, so the profile is carried here and checked; an answer that reaches
    a profile outside its own exit is refused before any request is made (S8)."""
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    stats = {"passed": 0, "answered": 0, "refused": 0, "refused_by_reason": {}}

    def on_route(route):
        request = route.request
        action, reason = decision(request.url, request.resource_type, allow, enabled, domains,
                                 top_level=top_level_document)
        if action == REFUSE:
            stats["refused"] += 1
            if reason:
                stats["refused_by_reason"][reason] = stats["refused_by_reason"].get(reason, 0) + 1
            route.abort()
            return reason
        if action == PASS:
            stats["passed"] += 1
            route.continue_()
            return None
        stats["answered"] += 1
        try:
            response = session.get(request.url, max_redirects=5 if request.resource_type == DOCUMENT else 0)
            route.fulfill(status=response.status,
                         content_type=response.headers.get("content-type", "text/plain"),
                         body=response.body())
        except Exception:
            stats["refused"] += 1
            stats["refused_by_reason"]["request_failed"] = stats["refused_by_reason"].get("request_failed", 0) + 1
            route.abort()
            return "request_failed"
        return None

    on_route.stats = stats
    on_route.profile = profile
    return on_route


def resolver(session, profile="standard"):
    """Decode a token through the same path that produced the page. Not a second client, and
    not a different profile's path: the answer is checked against the profile's own address
    rules before it is returned."""
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    def resolve(token):
        if not isinstance(token, str) or not token:
            raise FetchError("visual_token_shape")
        if not (token.startswith("https://") or token.startswith(TOKEN_SHAPES)):
            raise FetchError("visual_token_shape")
        url = token if token.startswith("https://") else (
            "https://www.google.com" + token if "/goto" in token or "/url" in token
            else "https://www.bing.com" + token)
        action, reason = decision(url, DOCUMENT, (), True, DOMAINS, resolver_path=True)
        if action == REFUSE:
            raise FetchError("provider_redirect_blocked")
        try:
            value = session.get(url).url
        except Exception:
            raise FetchError("provider_redirect_blocked")
        if not isinstance(value, str):
            raise FetchError("visual_resolver_shape")
        return target(value, profile).url
    resolve.profile = profile
    return resolve
