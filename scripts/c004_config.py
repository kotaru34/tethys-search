"""C004 IPv4-only namespace plan and nftables rendering. No host mutations."""
import ipaddress as ip
import re

NS = {"uplink":"ts4-uplink","private":"ts4-private","tor":"ts4-tor"}
HOST = {"private":("ts4ph","198.19.240.1","198.19.240.2"),
        "tor":("ts4th","198.19.240.5","198.19.240.6")}
TRANSIT = {"private":("ts4pg","198.19.240.9","198.19.240.10"),
           "tor":("ts4tg","198.19.240.13","198.19.240.14")}
LAB = ip.IPv4Network("198.19.240.0/28")
DENIED = ("0.0.0.0/8","10.0.0.0/8","100.64.0.0/10","127.0.0.0/8",
          "169.254.0.0/16","172.16.0.0/12","192.0.0.0/24","192.0.2.0/24",
          "192.88.99.0/24","192.168.0.0/16","198.18.0.0/15","198.51.100.0/24",
          "203.0.113.0/24","224.0.0.0/4","240.0.0.0/4")
IFACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")
KEYS = {"nic","address","gateway","dns","expected_exit","blocked_public","router_fail_closed_confirmed"}

def public(raw):
    a=ip.IPv4Address(raw)
    if not a.is_global or any(a in ip.IPv4Network(n) for n in DENIED):
        raise ValueError("global IPv4 required")
    return str(a)

def validate(raw):
    if set(raw)-{"mtu"}!=KEYS or raw["router_fail_closed_confirmed"] is not True:
        raise ValueError("explicit upstream router fail-closed confirmation required")
    mtu=raw.get("mtu",1400)
    if type(mtu) is not int or not 576<=mtu<=9000:
        raise ValueError("invalid IPv4 path MTU")
    nic=raw["nic"]
    if not isinstance(nic,str) or not IFACE.fullmatch(nic) or nic in {"lo","docker0",*NS.values()} or nic.startswith("ts4"):
        raise ValueError("invalid dedicated interface")
    a=ip.IPv4Interface(raw["address"])
    g=ip.IPv4Address(raw["gateway"])
    if a.network.overlaps(LAB) or a.network.prefixlen>30 or g not in a.network or g in (a.ip,a.network.network_address,a.network.broadcast_address) or a.ip in (a.network.network_address,a.network.broadcast_address):
        raise ValueError("invalid dedicated transit address/gateway")
    if not isinstance(raw["blocked_public"],list) or len(raw["blocked_public"])>128:
        raise ValueError("invalid additional denied CIDR inventory")
    blocked=sorted({str(ip.IPv4Network(x,strict=True)) for x in raw["blocked_public"]})
    d=public(raw["dns"])
    e=public(raw["expected_exit"])
    if any(ip.IPv4Address(d) in ip.IPv4Network(n) for n in blocked) or ip.IPv4Address(d) in a.network:
        raise ValueError("DNS cannot use local or blocked range")
    return {"nic":nic,"address":str(a),"gateway":str(g),"dns":d,"expected_exit":e,
            "blocked_public":blocked,"router_fail_closed_confirmed":True,"mtu":mtu}

def denied(v):
    # Include the transit subnet even when the operator uses globally numbered transit.
    ranges=set(DENIED)|set(v["blocked_public"])|{str(ip.IPv4Interface(v["address"]).network)}
    return ", ".join(str(n) for n in ip.collapse_addresses(ip.IPv4Network(x) for x in ranges))

def host_rules(standard_bridge):
    if not IFACE.fullmatch(standard_bridge):
        raise ValueError("invalid standard bridge")
    ports=[]
    for role,(dev,h,w) in HOST.items():
        ports.append(f'iifname "{dev}" ip saddr {w} ip daddr {h} ct state established accept')
    inbound="\n        ".join(ports)
    outbound="\n        ".join(f'oifname "{dev}" ip saddr {h} ip daddr {w} meta skuid 0 tcp dport 8080 accept' for dev,h,w in HOST.values())
    return f"""table inet tethys_c004 {{
    chain input {{
        type filter hook input priority -20; policy accept;
        {inbound}
        iifname {{ "ts4ph", "ts4th" }} counter drop
        iifname "{standard_bridge}" meta nfproto ipv6 counter reject with icmpv6 type admin-prohibited
    }}
    chain output {{
        type filter hook output priority -20; policy accept;
        {outbound}
        oifname {{ "ts4ph", "ts4th" }} counter drop
        oifname "{standard_bridge}" meta nfproto ipv6 counter drop
    }}
    chain forward {{
        type filter hook forward priority -20; policy accept;
        iifname {{ "ts4ph", "ts4th" }} counter drop
        oifname {{ "ts4ph", "ts4th" }} counter drop
        iifname "{standard_bridge}" meta nfproto ipv6 counter reject with icmpv6 type admin-prohibited
        oifname "{standard_bridge}" meta nfproto ipv6 counter drop
    }}
}}
"""

def worker_rules(role,v):
    _,h,w=HOST[role]
    _,g,p=TRANSIT[role]
    if role=="private":
        permitted=f"""oifname "transit" ip saddr {p} ip daddr {{ {denied(v)} }} counter reject
        oifname "transit" ip saddr {p} ip daddr {v['dns']} udp dport 53 accept
        oifname "transit" ip saddr {p} ip daddr {v['dns']} tcp dport 53 accept
        oifname "transit" ip saddr {p} meta nfproto ipv4 tcp dport {{ 80, 443 }} accept"""
    elif role=="tor":
        permitted=f'oifname "transit" ip saddr {p} ip daddr {g} tcp dport 9050 accept'
    else:
        raise ValueError("invalid profile")
    return f"""table inet tethys_worker {{
    chain input {{
        type filter hook input priority -20; policy drop;
        meta nfproto ipv6 counter drop
        iifname "lo" accept
        iifname "host" ip saddr {h} ip daddr {w} tcp dport 8080 accept
        iifname "transit" ct state established,related accept
    }}
    chain output {{
        type filter hook output priority -20; policy drop;
        meta nfproto ipv6 counter reject with icmpv6 type admin-prohibited
        oifname "lo" accept
        oifname "host" ip saddr {w} ip daddr {h} tcp sport 8080 ct state established accept
        {permitted}
        counter reject
    }}
    chain forward {{
        type filter hook forward priority -20; policy drop;
    }}
}}
"""

def uplink_rules(v):
    n=v["nic"]
    pg,_,p=TRANSIT["private"]
    tg,g,t=TRANSIT["tor"]
    return f"""table inet tethys_transport {{
    chain input {{
        type filter hook input priority -20; policy drop;
        meta nfproto ipv6 counter drop
        iifname "lo" accept
        iifname "{n}" ct state established,related accept
        iifname "{tg}" ip saddr {t} ip daddr {g} tcp dport 9050 accept
    }}
    chain output {{
        type filter hook output priority -20; policy drop;
        meta nfproto ipv6 counter reject with icmpv6 type admin-prohibited
        oifname "lo" accept
        oifname "{tg}" ip saddr {g} ip daddr {t} tcp sport 9050 ct state established accept
        oifname "{n}" ip daddr {{ {denied(v)} }} counter reject
        oifname "{n}" tcp dport 53 counter reject
        oifname "{n}" meta nfproto ipv4 meta l4proto tcp accept
        counter reject
    }}
    chain forward {{
        type filter hook forward priority -20; policy drop;
        meta nfproto ipv6 counter drop
        iifname "{pg}" oifname "{n}" ip saddr {p} ip daddr {{ {denied(v)} }} counter reject
        iifname "{pg}" oifname "{n}" ip saddr {p} ip daddr {v['dns']} udp dport 53 accept
        iifname "{pg}" oifname "{n}" ip saddr {p} ip daddr {v['dns']} tcp dport 53 accept
        iifname "{pg}" oifname "{n}" ip saddr {p} meta nfproto ipv4 tcp dport {{ 80, 443 }} accept
        iifname "{n}" oifname "{pg}" ip daddr {p} ct state established,related accept
        counter drop
    }}
}}
table ip tethys_nat {{
    chain postrouting {{
        type nat hook postrouting priority srcnat; policy accept;
        oifname "{n}" ip saddr {p} masquerade
    }}
}}
"""

def settings(baseline,role):
    if role not in HOST or "outgoing:" in baseline:
        raise ValueError("unexpected settings/profile")
    # Keep separate secrets/cache, no provider-side proxy override for Tor.
    out=baseline.replace('instance_name: "Tethys Search"',f'instance_name: "Tethys Search {role}"')
    out=out.replace("use_default_settings:\n  engines:\n    remove:\n","use_default_settings:\n  engines:\n    keep_only:\n      - bing\n      - brave\n      - duckduckgo\n      - wikipedia\n      - wikidata\n      - github\n      - arxiv\n      - bing images\n      - bing news\n      - hackernews\n      - ahmia\n    remove:\n",1)
    if "keep_only:" not in out:
        raise ValueError("unexpected accepted C003 baseline")
    # The Tor-only onion index is not loaded by the private profile.
    if role=="private":
        out=out.replace("      - ahmia\n","")
    out+="\noutgoing:\n  request_timeout: 12.0\n  max_request_timeout: 20.0\n  retries: 0\n  enable_http2: false\n"
    if role=="tor":
        out+="  using_tor_proxy: true\n  proxies:\n    all://:\n      - socks5h://"+TRANSIT["tor"][1]+":9050\n"
    return out

def torrc(data):
    _,g,t=TRANSIT["tor"]
    return f"""ClientOnly 1
ClientUseIPv4 1
ClientUseIPv6 0
ClientRejectInternalAddresses 1
SafeSocks 1
SocksPort {g}:9050 NoIPv6Traffic IsolateSOCKSAuth IsolateDestAddr
SocksPolicy accept {t}/32
SocksPolicy reject *
ControlPort 0
DNSPort 0
TransPort 0
RunAsDaemon 0
DataDirectory {data}
Log notice stdout
SafeLogging 1
"""
