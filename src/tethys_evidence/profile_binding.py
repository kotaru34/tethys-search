"""Bind an executing path to one profile: the exit, the identity, and the guard must agree.

A profile is an exit. A browser launched without the profile's exit is not that profile, and a
guard bound to one profile cannot answer for another. The identity must match the exit it is
used through: an identity drawn for one address and carried to a different one is the leak the
providers read, so the geoip lookup is taken through the proxy, not around it.

Nothing here contacts a provider. It states what a binding requires and refuses the shapes that
break it, so a caller cannot mix a profile's parts.
"""
from urllib.parse import urlsplit

from tethys_search.fetch_policy import FetchError, PROFILES
from tethys_search.fetch_snapshot import suffix_match
from tethys_evidence import guard

PORT = 9050

def proxy_option(profile, transit):
    """The proxy a profile's browser must be launched with. A profile reaches the network
    through its own transit and nothing else; a proxy from another profile is refused."""
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    if not isinstance(transit, dict):
        raise FetchError("transit_shape")
    if transit.get("profile") != profile:
        raise FetchError("profile_transit_mismatch")
    host = transit.get("host")
    port = transit.get("port", PORT)
    if not isinstance(host, str) or not host:
        raise FetchError("transit_shape")
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise FetchError("transit_port")
    return {"server": f"socks5h://{host}:{port}"}

def namespace_option(profile, namespace):
    """A profile whose exit is a network namespace. There is no proxy for it; the exit is the
    namespace, and the identity is taken through that exit. A namespace belonging to another
    profile is refused. A browser is not given its own route: it runs inside the namespace, or
    the broker answers for it, and the guard decides at the point of request."""
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    if namespace != profile:
        raise FetchError("profile_namespace_mismatch")
    return {"namespace": profile}


def launch_options(profile, transit, geoip=True):
    """A browser launch bound to one profile. A proxy without geoip is refused: the lookup
    would not be taken through the exit, so the identity would not match it. That is the shape
    the providers read as a mismatch, and here it is not allowed to happen quietly."""
    option = proxy_option(profile, transit)
    if not geoip:
        raise FetchError("geoip_required_for_bound_exit")
    return {"proxy": option, "geoip": True}

def guard_for(profile, session, allow=(), domains=None):
    """The guard for the same profile the browser was bound to. No second profile is used to
    answer, so no request is decided by rules belonging to a different exit."""
    return guard.handler(session, profile, allow, True, domains or guard.DOMAINS)

def check(profile, launch, on_route):
    """A binding is only valid if every part names the same profile."""
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    if not isinstance(launch, dict):
        raise FetchError("binding_shape")
    if on_route.profile != profile:
        raise FetchError("profile_mismatch")
    if launch.get("geoip") is not True:
        raise FetchError("geoip_required_for_bound_exit")
    exit_kind = None
    if launch.get("proxy"):
        server = urlsplit(launch["proxy"].get("server", "")).hostname
        if not server:
            raise FetchError("binding_shape")
        exit_kind = ("proxy", server)
    elif launch.get("namespace"):
        if launch["namespace"] != profile:
            raise FetchError("profile_namespace_mismatch")
        exit_kind = ("namespace", profile)
    else:
        raise FetchError("no_bound_exit")
    return {"profile": profile, "exit": exit_kind[0], "exit_host": exit_kind[1], "geoip": True}
