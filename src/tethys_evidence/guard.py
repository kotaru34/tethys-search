"""The request guard for the executing path, with the document kept on the browser's own stack.

Measured on the same exit, same engine, same code path (2026-12-29, three settings in one
process): a top-level document answered by a different client returns a challenge shell with no
rows, while the same document continued by the browser's own stack returns rows. The fingerprint
the providers require is produced by the browser's stack, so the guard may decide about a request
but must not become the client that made it.

Consequences, tested offline here:
  - the top-level document is not answered; it is continued by the browser's own stack;
  - media and tracker requests are refused before anything is sent;
  - a browser bound to a profile's exit makes its requests through that exit, so a request
    through the bound browser is the profile's path; nothing is answered by a second client.
  - a tunnel carries the browser's own TLS stack end to end, so a connection decision can be
    made from the host in the CONNECT line only. Path rules belong to requests, not to
    connections, and are never claimed for a tunnel.

A token is decoded by asking the provider through the same path that produced the page, never
guessed and never through a different client.
"""
from urllib.parse import urlsplit

from tethys_search.fetch_filters import blocked, DOMAINS, MEDIA
from tethys_search.fetch_policy import FetchError, target
from tethys_quality.pool_cache import PROFILES
from tethys_search.fetch_snapshot import suffix_match

DOCUMENT = "document"
PASS = "pass"
REFUSE = "refuse"
ANSWER = "answer"
TOKEN_SHAPES = ("/goto", "/url", "/ck/a")


def decision(url, resource=DOCUMENT, allow=(), enabled=True, domains=DOMAINS, bound=False,
             resolver_path=False):
    """What the guard does with one request. Returns (action, reason).

    A bound browser's request is the profile's own path, so it is not answered by a second
    client. An unbound browser (the offline namespace) has no route, so its requests are
    answered through the injected path — except the top-level document, which is the fact the
    providers read as the client, and is therefore never answered by another client: an
    unbound browser cannot make one, so the path says so instead of pretending.
    """
    reason = blocked(url, resource, allow, enabled, domains)
    if reason:
        return REFUSE, reason
    if resolver_path:
        # A resolver request is not a browser request. It is made by the same session that
        # produced the page, so it is answered through that path and never by another client.
        return ANSWER, None
    if bound or resource == DOCUMENT:
        return PASS, None
    return ANSWER, reason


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
    if suffix_match(host, domains):
        return REFUSE, "tracker_domain"
    return PASS, None


def hosts_for(allow=(), domains=DOMAINS):
    """The hosts a scoped route may be registered for. Registering a route for every request
    answers the document too, which is what removes the fingerprint."""
    return sorted(set(allow) | set(domains))


def handler(session=None, profile="standard", allow=(), enabled=True, domains=DOMAINS,
           bound=False, max_redirects=5):
    """A route handler built from the decisions above. A bound browser's requests are the
    profile's own path and are continued; a document is never answered by another client."""
    """A route handler built from the decisions above."""
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    stats = {"passed": 0, "answered": 0, "refused": 0, "refused_by_reason": {}}

    def on_route(route):
        request = route.request
        action, reason = decision(request.url, request.resource_type, allow, enabled, domains,
                                bound)
        if action == REFUSE:
            stats["refused"] += 1
            stats["refused_by_reason"][reason] = stats["refused_by_reason"].get(reason, 0) + 1
            route.abort()
            return reason
        if action == PASS:
            stats["passed"] += 1
            route.continue_()
            return None
        stats["answered"] += 1
        if session is None:
            raise FetchError("no_path_to_answer")
        try:
            response = session.get(request.url,
                                  max_redirects=max_redirects if request.resource_type == DOCUMENT else 0)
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
    on_route.bound = bound
    return on_route


def resolver(session=None, profile="standard", path=None):
    """Decode a token through the same path that produced the page — the same browser, the same
    exit, never a second client."""
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    if session is None and path is None:
        raise FetchError("no_path_to_answer")

    def resolve(token):
        if not isinstance(token, str) or not token:
            raise FetchError("visual_token_shape")
        if not (token.startswith("https://") or token.startswith(TOKEN_SHAPES)):
            raise FetchError("visual_token_shape")
        url = token if token.startswith("https://") else (
            "https://www.google.com" + token if "/goto" in token or "/url" in token
            else "https://www.bing.com" + token)
        if blocked(url, DOCUMENT, (), True, DOMAINS):
            raise FetchError("provider_redirect_blocked")
        try:
            value = session.get(url).url if session is not None else path(url)
        except Exception:
            raise FetchError("provider_redirect_blocked")
        if not isinstance(value, str):
            raise FetchError("visual_resolver_shape")
        return target(value, profile).url

    resolve.profile = profile
    return resolve


def scoped_route(profile, session=None, allow=(), domains=DOMAINS, bound=True):
    """A route registered for the hosts a profile may reach, not for every request.

    A route registered for every request answers the document through another client, which is
    what removes the fingerprint. Registering per host keeps the decision at the point of request
    without turning the guard into the client: the browser's own stack makes the request, and the
    guard refuses it before anything is sent. This is the shape that produced rows.
    """
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    on_route = handler(session, profile, allow, True, domains, bound)
    return {"hosts": hosts_for(allow, domains), "handler": on_route,
            "connection_decision": connection_decision}
