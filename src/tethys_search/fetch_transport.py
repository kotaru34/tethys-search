"""Bounded HTTP transport. All DNS and connection choices are explicit."""
from dataclasses import dataclass
import http.client
import ipaddress
import secrets
import socket
import ssl
import struct
import time
import zlib
from .fetch_policy import FetchError,target,redirect,checked_answers,public_ipv4
from .fetch_filters import blocked,DOMAINS
from .fetch_cache_policy import origin_ttl,MAX_TTL
from tethys_quality.pool_cache import socket_of, wrap

MAX_BODY=2*1024*1024
MAX_TOTAL=12*1024*1024
MAX_REQUESTS=48
REDIRECTS={301,302,303,307,308}
# Preserve security and CORS headers but never cookies, authentication, hop-by-hop
# headers or compressed encodings. Body is requested in identity encoding only.
HEADER_NAMES=frozenset(("content-type","content-language","content-security-policy",
    "content-security-policy-report-only","x-content-type-options","x-frame-options",
    "access-control-allow-origin","access-control-allow-methods","access-control-allow-headers",
    "cross-origin-resource-policy","cross-origin-opener-policy","cross-origin-embedder-policy",
    "referrer-policy","location","last-modified","etag"))

@dataclass
class Reply:
    url:str
    status:int
    headers:dict
    body:bytes
    redirects:int=0
    cache_ttl:int=0

class Budget:
    def __init__(self,seconds=75):
        self.end=time.monotonic()+seconds
        self.requests=0
        self.bytes=0
    def remaining(self):
        left=self.end-time.monotonic()
        if left<=0:
            raise FetchError("deadline")
        return min(left,12)
    def request(self):
        self.remaining()
        self.requests+=1
        if self.requests>MAX_REQUESTS:
            raise FetchError("request_budget")
    def add(self,n):
        self.bytes+=n
        if self.bytes>MAX_TOTAL:
            raise FetchError("byte_budget")

def recv_exact(sock,n):
    b=bytearray()
    while len(b)<n:
        part=sock.recv(n-len(b))
        if not part:
            raise FetchError("socks_eof")
        b.extend(part)
    return bytes(b)

def ipv4_socket(address,port,timeout):
    # No getaddrinfo, no implicit proxy, no IPv6 socket.
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect((str(ipaddress.IPv4Address(address)),port))
        return sock
    except BaseException:
        sock.close()
        raise

def socks_request(proxy,auth,cmd,host,port,timeout):
    s=ipv4_socket(proxy[0],proxy[1],timeout)
    try:
        s.sendall(b"\x05\x01\x02")
        if recv_exact(s,2)!=b"\x05\x02":
            raise FetchError("tor_auth_unavailable")
        a=auth.encode("ascii")
        s.sendall(b"\x01"+bytes([len(a)])+a+b"\x01x")
        if recv_exact(s,2)!=b"\x01\x00":
            raise FetchError("tor_auth_failed")
        h=host.encode("ascii")
        # SOCKS5 domain form for the original hostname, or a numeric IPv4
        # previously validated and obtained via the same remote Tor resolver.
        # No local DNS resolution; Tor receives a pinned numeric target.
        s.sendall(bytes([5,cmd,0,3,len(h)])+h+struct.pack("!H",port))
        ver,rep,rsv,atyp=recv_exact(s,4)
        if ver!=5 or rsv!=0 or rep!=0:
            raise FetchError("tor_connect_failed" if cmd==1 else "tor_dns_failed")
        if atyp==1:
            answer=socket.inet_ntoa(recv_exact(s,4))
        elif atyp==3:
            answer=recv_exact(s,recv_exact(s,1)[0]).decode("ascii")
        elif atyp==4:
            recv_exact(s,16)
            raise FetchError("ipv6_unsupported")
        else:
            raise FetchError("tor_invalid_reply")
        recv_exact(s,2)
        return s,answer
    except BaseException:
        s.close()
        raise

class Transport:
    def __init__(self,profile,dns,extra=(),tor_proxy=None,budget=None,domains=DOMAINS,pool=None):
        self.profile=profile
        self.extra=tuple(extra)
        self.dns=public_ipv4(dns,self.extra) if profile!="tor" else None
        self.tor_proxy=tor_proxy
        self.auth=secrets.token_hex(16)
        self.budget=budget or Budget()
        self.domains=domains
        self.pool=pool
        self.ssl=ssl.create_default_context()
    def resolve(self,t):
        if t.literal:
            return public_ipv4(t.host,self.extra)
        if self.profile=="tor":
            s,answer=socks_request(self.tor_proxy,self.auth,0xf0,t.host,0,self.budget.remaining())
            s.close()
            return public_ipv4(answer,self.extra)
        import dns.resolver
        r=dns.resolver.Resolver(configure=False)
        r.nameservers=[self.dns]
        r.timeout=min(3,self.budget.remaining())
        r.lifetime=min(7,self.budget.remaining())
        try:
            a=r.resolve(t.host+".","A",search=False)
        except (dns.exception.DNSException,OSError):
            raise FetchError("dns_failed") from None
        return checked_answers([x.address for x in a],self.extra)[0]
    def origin(self,t):
        # A connection is only ever reused for the same profile and the same origin.
        return (t.host,t.port)

    def read_exact(self,fp,n):
        # BufferedReader.read(n) returns at most n bytes and does not close the reader, so
        # the reader stays attached to the connection at the end of the message.
        part=fp.read(n)
        if len(part)!=n:
            raise FetchError("incomplete_body")
        self.budget.add(len(part))
        return part

    def read_boundary(self,fp,limit):
        """Read to the end of a chunked message and stop there, so the reader sits at the
        boundary of the next message."""
        body=bytearray()
        while True:
            line=fp.readline(64)
            if not line:
                raise FetchError("incomplete_body")
            try:
                size=int(line.split(b";")[0],16)
            except ValueError:
                raise FetchError("invalid_chunk")
            if size==0:
                # Terminal chunk: optional trailers, then an empty line. Reading that line
                # leaves the reader exactly at the next message boundary.
                while True:
                    trailer=fp.readline(256)
                    if not trailer:
                        raise FetchError("incomplete_body")
                    if trailer in (b"\r\n",b"\n"):
                        break
                    if len(trailer)>256:
                        raise FetchError("header_budget")
                return bytes(body)
            if len(body)+size>limit:
                raise FetchError("body_budget")
            body.extend(self.read_exact(fp,size))
            if fp.readline(2)!=b"\r\n":
                raise FetchError("invalid_chunk")

    def connect(self,t):
        if t.onion:
            if self.profile!="tor":
                raise FetchError("onion_requires_tor")
            s,_=socks_request(self.tor_proxy,self.auth,1,t.host,t.port,self.budget.remaining())
        else:
            addr=self.resolve(t)
            if self.profile=="tor":
                s,_=socks_request(self.tor_proxy,self.auth,1,addr,t.port,self.budget.remaining())
            else:
                s=ipv4_socket(addr,t.port,self.budget.remaining())
        try:
            if t.scheme=="https":
                s=self.ssl.wrap_socket(s,server_hostname=t.host)
            return s
        except BaseException:
            s.close()
            raise
    def once(self,t,method="GET",limit=MAX_BODY):
        self.budget.request()
        pooled=self.pool is not None
        # The pooled object is always the buffered reader that owns the connection. Bytes
        # already in its buffer belong to the next message, so a connection must be handed
        # back with its reader, not as a bare socket.
        reader=self.pool.take(self.profile,self.origin(t)) if pooled else None
        if reader is not None:
            sock=socket_of(reader)
        else:
            sock=self.connect(t)
            if pooled:
                reader,sock=wrap(sock)
        conn=http.client.HTTPConnection(t.host,t.port,timeout=self.budget.remaining())
        conn.sock=sock
        conn.auto_open=0 # never invoke HTTPConnection's own resolver/reconnect
        resp=None
        boundary=False
        try:
            conn.request(method,t.path,headers={"Host":t.host,
                "User-Agent":"Mozilla/5.0 (compatible; TethysSearch/1.0; retrieval)",
                "Accept":"*/*","Accept-Encoding":"gzip, identity",
                "Connection":"keep-alive" if pooled else "close"})
            # HTTPConnection.getresponse closes the underlying socket early on
            # Connection: close responses; retain it for deadline-controlled reads.
            resp=http.client.HTTPResponse(sock,method=method)
            if reader is not None:
                # Reuse the reader that owns this connection; a new makefile would discard
                # bytes already read for the next message.
                resp.fp=reader
            resp.begin()
            if sum(len(k)+len(v) for k,v in resp.getheaders())>65536:
                raise FetchError("header_budget")
            cache_ttl=origin_ttl(resp.getheaders(),t.url)
            headers={}
            for k,v in resp.getheaders():
                k=k.lower()
                if k in HEADER_NAMES and len(v)<=8192 and not any(ord(c)<32 and c!="\t" or ord(c)==127 for c in v):
                    if k in headers:
                        # Ambiguous redirect / content type is not safe to interpret.
                        if k in ("location","content-type"):
                            raise FetchError("ambiguous_header")
                        continue
                    headers[k]=v
            if resp.status in REDIRECTS or method=="HEAD":
                # A message with no body ends at the header block, which is a boundary.
                # A body is pooled only when its framing is known, so nothing past the
                # boundary is read.
                if pooled:
                    if resp.length is None and not resp.chunked:
                        boundary=True
                    elif resp.length is not None:
                        if resp.length>limit:
                            raise FetchError("body_budget")
                        self.read_exact(resp.fp,resp.length)
                        boundary=True
                return Reply(t.url,resp.status,headers,b"",cache_ttl=cache_ttl)
            enc=resp.getheader("Content-Encoding","identity").strip().lower()
            if enc not in ("","identity","gzip","deflate"):
                raise FetchError("unsupported_content_encoding")
            inflater=zlib.decompressobj(31 if enc=="gzip" else 15) if enc in ("gzip","deflate") else None
            length=resp.getheader("Content-Length")
            transfer=resp.getheader("Transfer-Encoding","").strip().lower()
            if transfer not in ("","chunked") or (transfer and length is not None):
                raise FetchError("ambiguous_framing")
            if length is not None:
                try:
                    if int(length)<0 or int(length)>limit:
                        raise FetchError("body_budget")
                except ValueError:
                    raise FetchError("invalid_length") from None
            if pooled and (length is not None or transfer=="chunked"):
                boundary=True
            body=bytearray()
            wire=0
            if boundary:
                part=(self.read_exact(resp.fp,int(length)) if length is not None
                      else self.read_boundary(resp.fp,limit))
                wire=len(part)
                if inflater:
                    try:
                        part=inflater.decompress(part,limit+1-len(body))
                    except zlib.error:
                        raise FetchError("invalid_compression") from None
                    # A tail that was not consumed means the decoded body exceeds the
                    # budget: that is a length problem, not a malformed stream. Only data
                    # beyond the message boundary is a compression fault.
                    if inflater.unconsumed_tail:
                        raise FetchError("body_budget")
                    if inflater.unused_data:
                        raise FetchError("invalid_compression")
                body.extend(part)
            else:
                while True:
                    sock.settimeout(self.budget.remaining())
                    part=resp.read1(65536)
                    if not part:
                        break
                    wire+=len(part)
                    if wire>limit:
                        raise FetchError("body_budget")
                    self.budget.add(len(part))
                    if inflater:
                        try:
                            part=inflater.decompress(part,limit+1-len(body))
                        except zlib.error:
                            raise FetchError("invalid_compression") from None
                        if inflater.unconsumed_tail or inflater.unused_data:
                            raise FetchError("body_budget" if inflater.unconsumed_tail else "invalid_compression")
                        self.budget.add(len(part))
                    body.extend(part)
                    if len(body)>limit:
                        raise FetchError("body_budget")
            if length is not None and wire!=int(length):
                raise FetchError("incomplete_body")
            if inflater and not inflater.eof:
                raise FetchError("invalid_compression")
            return Reply(t.url,resp.status,headers,bytes(body),cache_ttl=cache_ttl)
        finally:
            if pooled and boundary and resp is not None and resp.fp is not None:
                # Detach the reader from this response before pooling it: HTTPResponse.__del__
                # closes the file it was built on, which would close the pooled connection
                # after this call returns. The reader, and any bytes it already holds, belong
                # to the connection, not to this one response.
                reader=resp.fp
                resp.fp=None
                self.pool.give(self.profile,self.origin(t),reader)
            else:
                if resp is not None:
                    resp.close()
                conn.close()
    def get(self,url,*,method="GET",resource="document",allow=(),adblock=True,
            follow=True,limit=MAX_BODY):
        if method not in ("GET","HEAD"):
            raise FetchError("method_blocked")
        t=target(url,self.profile,self.extra)
        visited=set()
        ttl=MAX_TTL
        for hop in range(6):
            if t.url in visited:
                raise FetchError("redirect_loop")
            visited.add(t.url)
            reason=blocked(t.url,resource,allow,adblock,self.domains)
            if reason:
                raise FetchError(reason)
            try:
                reply=self.once(t,method,limit)
            except ssl.SSLError:
                raise FetchError("tls_failed") from None
            except (TimeoutError,socket.timeout):
                raise FetchError("timeout") from None
            except (OSError,http.client.HTTPException,ValueError):
                raise FetchError("transport_failed") from None
            reply.redirects=hop
            ttl=min(ttl,reply.cache_ttl)
            reply.cache_ttl=ttl
            if reply.status not in REDIRECTS:
                return reply
            nxt=redirect(t,reply.headers.get("location"),self.profile,self.extra)
            if not follow:
                # The browser must not follow redirects on its own. Its caller
                # may pre-resolve the main document and navigate to the final URL.
                raise FetchError("subresource_redirect_blocked")
            t=nxt
        raise FetchError("redirect_budget")
