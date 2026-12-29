"""Strict URL and IPv4 destination policy shared by all C005 transports."""
from dataclasses import dataclass
import base64
import hashlib
import ipaddress
import re
import socket
from urllib.parse import urlsplit, urlunsplit, quote, urljoin

PROFILES=("standard","private","tor")
BLOCKED=tuple(ipaddress.IPv4Network(x) for x in (
    "0.0.0.0/8","10.0.0.0/8","100.64.0.0/10","127.0.0.0/8","169.254.0.0/16",
    "172.16.0.0/12","192.0.0.0/24","192.0.2.0/24","192.88.99.0/24",
    "192.168.0.0/16","198.18.0.0/15","198.51.100.0/24","203.0.113.0/24",
    "224.0.0.0/4","240.0.0.0/4"))
LOCAL_SUFFIXES=("localhost","local","internal","lan","home.arpa","invalid","test","example")
LABEL=re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")

class FetchError(Exception):
    """Only constant, controlled error codes cross trust boundaries."""
    def __init__(self,code):
        super().__init__(code)
        self.code=code

@dataclass(frozen=True)
class Target:
    url:str
    scheme:str
    host:str
    port:int
    path:str
    onion:bool
    literal:bool

def public_ipv4(value,extra=()):
    try:
        addr=ipaddress.IPv4Address(value)
    except (ValueError,TypeError):
        raise FetchError("ipv6_or_invalid_address") from None
    if not addr.is_global or any(addr in n for n in (*BLOCKED,*extra)):
        raise FetchError("destination_blocked")
    return str(addr)

def valid_onion(host):
    if not re.fullmatch(r"[a-z2-7]{56}\.onion",host):
        return False
    raw=base64.b32decode(host[:-6].upper())
    return raw[34:]==b"\x03" and raw[32:34]==hashlib.sha3_256(b".onion checksum"+raw[:32]+raw[34:]).digest()[:2]

def target(raw,profile,extra=()):
    if profile not in PROFILES:
        raise FetchError("invalid_profile")
    if not isinstance(raw,str) or not 1<=len(raw)<=8192 or any(ord(c)<33 or ord(c)==127 or c=="\\" for c in raw):
        raise FetchError("invalid_url")
    try:
        p=urlsplit(raw)
        host=p.hostname
        port=p.port
    except (ValueError,UnicodeError):
        raise FetchError("invalid_url") from None
    if p.scheme not in ("http","https") or not host or p.username is not None or p.password is not None or "%" in p.netloc:
        raise FetchError("invalid_url")
    if ":" in host or "[" in p.netloc or "]" in p.netloc:
        raise FetchError("ipv6_unsupported")
    try:
        host=host.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError:
        raise FetchError("invalid_host") from None
    if not host or len(host)>253:
        raise FetchError("invalid_host")
    expected=443 if p.scheme=="https" else 80
    if port is not None and port!=expected:
        raise FetchError("port_blocked")
    onion=host.endswith(".onion")
    literal=False
    if onion:
        if profile!="tor":
            raise FetchError("onion_requires_tor")
        if not valid_onion(host):
            raise FetchError("invalid_onion")
    else:
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            try:
                socket.inet_aton(host)
            except OSError:
                pass
            else:
                raise FetchError("ambiguous_ipv4")
            labels=host.split(".")
            if len(labels)<2 or not all(LABEL.fullmatch(x) for x in labels) or labels[-1].isdigit() or labels[-1].startswith("0x"):
                raise FetchError("invalid_host")
            if any(host==s or host.endswith("."+s) for s in LOCAL_SUFFIXES):
                raise FetchError("destination_blocked")
        else:
            public_ipv4(host,extra)
            literal=True
    path=quote(p.path or "/",safe="/%:@!$&'()*+,;=-._~")
    query=quote(p.query,safe="/%?:@!$&'()*+,;=-._~")
    url=urlunsplit((p.scheme,host,path,query,""))
    return Target(url,p.scheme,host,expected,path+("?" +query if query else ""),onion,literal)

def redirect(current,location,profile,extra=()):
    if not isinstance(location,str) or len(location)>8192:
        raise FetchError("invalid_redirect")
    nxt=target(urljoin(current.url,location),profile,extra)
    if current.scheme=="https" and nxt.scheme!="https":
        raise FetchError("https_downgrade")
    if current.onion!=nxt.onion:
        raise FetchError("onion_boundary")
    return nxt

def checked_answers(values,extra=()):
    if not values or len(values)>64:
        raise FetchError("dns_no_ipv4")
    # Reject the entire answer set if any A record is forbidden.
    return tuple(dict.fromkeys(public_ipv4(x,extra) for x in values))

def network_guard(uid,nic,dns,extra=()):
    if type(uid) is not int or uid<1 or not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}",nic):
        raise FetchError("invalid_guard")
    dns=public_ipv4(dns,extra)
    denied=", ".join(str(n) for n in ipaddress.collapse_addresses((*BLOCKED,*extra)))
    return f"""table inet tethys_c005 {{
 chain output {{
  type filter hook output priority -25; policy accept;
  meta skuid {uid} meta nfproto ipv6 counter reject with icmpv6 type admin-prohibited
  meta skuid {uid} fib daddr type local counter reject
  meta skuid {uid} ip daddr {{ {denied} }} counter reject
  meta skuid {uid} oifname "{nic}" ip daddr {dns} udp dport 53 accept
  meta skuid {uid} oifname "{nic}" ip daddr {dns} tcp dport 53 accept
  meta skuid {uid} oifname "{nic}" meta nfproto ipv4 tcp dport {{ 80, 443 }} accept
  meta skuid {uid} counter reject
 }}
}}
"""

def visual_guard(uid, nic, dns, extra=(), resolvers=()):
    """The guard for a visual job whose browser is bound to the profile's exit.

    A bound browser resolves and connects by itself, so the guard must accept the resolver the
    browser actually uses. The existing guard accepts DNS only to the profile's DNS server; a
    process with no route uses the system resolver, and that is why the same account was refused
    name resolution while the path itself was fine. Here the browser's resolver is part of the
    profile path, so it is accepted for the same uid, on the same interface, for the same ports.

    Nothing is widened beyond the profile: the same denied ranges, no IPv6, no local
    destinations, no ports other than 80/443 and DNS.
    """
    if type(uid) is not int or uid < 1 or not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", nic):
        raise FetchError("invalid_guard")
    dns = public_ipv4(dns, extra)
    # Identical to the existing guard, plus the resolver the bound browser actually uses. The
    # caller passes it; nothing is assumed here. Without it there is no difference to make, so
    # the function refuses rather than hard-coding an address.
    # A bound browser uses the system resolver, which may name more than one server. Each one
    # is accepted for the same uid, on the same interface, for DNS only. An empty list means
    # nothing was named, so nothing is added.
    named = [public_ipv4(x, extra) for x in (resolvers or ())]
    if not named:
        raise FetchError("no_resolver_for_bound_browser")
    denied = ", ".join(str(n) for n in ipaddress.collapse_addresses((*BLOCKED, *extra)))
    # One line per protocol, as the existing guard writes them; a transport set in this
    # position is not accepted by nft and the file fails to load.
    resolver_lines = "\n".join(
        f'  meta skuid {uid} oifname "{nic}" ip daddr {r} {proto} dport 53 accept'
        for r in dict.fromkeys(named) for proto in ("udp", "tcp"))
    return f"""table inet tethys_c005 {{
 chain output {{
  type filter hook output priority -25; policy accept;
  meta skuid {uid} meta nfproto ipv6 counter reject with icmpv6 type admin-prohibited
  meta skuid {uid} fib daddr type local counter reject
  meta skuid {uid} ip daddr {{ {denied} }} counter reject
  meta skuid {uid} oifname "{nic}" ip daddr {dns} udp dport 53 accept
  meta skuid {uid} oifname "{nic}" ip daddr {dns} tcp dport 53 accept
{resolver_lines}
  meta skuid {uid} oifname "{nic}" meta nfproto ipv4 tcp dport {{ 80, 443 }} accept
  meta skuid {uid} counter reject
 }}
}}
"""

def system_resolvers(path="/etc/resolv.conf", extra=()):
    """The resolver a bound browser actually uses: the nameservers its own process reads. A
    resolved address is not a resolver, so the value is taken from the file, not from an answer.
    A profile path that names no resolver cannot be guarded, so nothing is assumed here."""
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        raise FetchError("no_resolver_for_bound_browser") from None
    found = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "nameserver":
            for value in parts[1:2]:
                try:
                    found.append(public_ipv4(value, extra))
                except FetchError:
                    # An IPv6 nameserver is not part of this path: the guard is IPv4.
                    continue
    if not found:
        raise FetchError("no_resolver_for_bound_browser")
    return tuple(dict.fromkeys(found))
