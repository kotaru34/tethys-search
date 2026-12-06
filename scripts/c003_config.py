"""Pure C003 configuration rendering. No host mutation on import."""
import ipaddress
import re

PORTS = (18443, 18444)
DEFERRED_GOOGLE = ("google", "google images", "google news", "google videos", "google cse",
                   "google cse images", "google scholar", "google play apps", "google play movies")
BACKEND_NAME = "tethys-search-backend.invalid"
STATE = "/etc/tethys-search/ingress"
AUTH_RUNTIME = "/run/tethys-search-ingress"
RFC1918 = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")

def private_ipv4(raw):
    ip = ipaddress.IPv4Address(raw)
    if not any(ip in n for n in RFC1918):
        raise ValueError("use an explicit RFC1918 IPv4 address")
    return str(ip)

def hostname(raw):
    s = raw.lower().strip().rstrip(".")
    if len(s) > 253 or "." not in s or not all(LABEL.fullmatch(p) for p in s.split(".")):
        raise ValueError("use a fully qualified DNS name, without URL or port")
    return s

def inputs(bind, edge, family, ai_source):
    bind, edge, ai_source = map(private_ipv4, (bind, edge, ai_source))
    family = hostname(family)
    if len({bind, edge, ai_source}) != 3:
        raise ValueError("distinct VM, Caddy and AI source IPv4 addresses required")
    try:
        ipaddress.ip_address(family)
    except ValueError:
        pass
    else:
        raise ValueError("family hostname must be a DNS name")
    return bind, edge, family, ai_source

def nft_rules(bind, edge, ai_source):
    bind, edge, ai_source = map(private_ipv4, (bind, edge, ai_source))
    if len({bind, edge, ai_source}) != 3:
        raise ValueError("distinct VM, Caddy and AI source IPv4 addresses required")
    return f"""destroy table inet tethys_c003
table inet tethys_c003 {{
    chain ingress {{
        type filter hook input priority -10; policy accept;
        iifname "lo" accept
        ip daddr {bind} ip saddr {edge} tcp dport 18443 accept
        ip daddr {bind} ip saddr {ai_source} tcp dport 18444 accept
        tcp dport {{ 18443, 18444 }} drop
    }}
}}
"""

def nginx_config(bind, edge, family, ai_source):
    bind, edge, family, ai_source = inputs(bind, edge, family, ai_source)
    api = bind
    def common(port, host, role, source):
        return f"""
        listen 127.0.0.1:{port} ssl;
        listen {bind}:{port} ssl;
        server_name {host};
        if ($host != {host}) {{ return 421; }}
        allow 127.0.0.1;
        allow {source};
        deny all;
        satisfy all;
        auth_basic "Tethys {role}";
        auth_basic_user_file {AUTH_RUNTIME}/{role}.htpasswd;
        ssl_certificate {STATE}/server.pem;
        ssl_certificate_key {STATE}/server.key;
        ssl_protocols TLSv1.2 TLSv1.3;
        add_header Referrer-Policy no-referrer always;
        add_header X-Content-Type-Options nosniff always;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host {host};
        proxy_set_header X-Forwarded-Host {host};
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header Forwarded "";
        proxy_set_header Authorization "";
        proxy_set_header Proxy-Authorization "";
        proxy_set_header X-Original-URL "";
        proxy_set_header X-Rewrite-URL "";
        proxy_connect_timeout 3s;
        proxy_read_timeout 35s;
        proxy_send_timeout 15s;
"""
    return f"""# Dedicated nginx process; never includes distribution sites.
user www-data;
worker_processes 1;
pid /run/tethys-search-ingress/nginx.pid;
error_log /dev/null crit;
events {{ worker_connections 128; }}
http {{
    access_log off;
    server_tokens off;
    client_max_body_size 32k;
    client_header_timeout 10s;
    client_body_timeout 10s;
    send_timeout 20s;
    keepalive_timeout 15s;
    client_body_temp_path /var/lib/tethys-search/ingress/body;
    proxy_temp_path /var/lib/tethys-search/ingress/proxy;
    proxy_max_temp_file_size 0;
    limit_req_status 429;
    limit_conn_status 429;
    limit_req_log_level error;
    limit_req_zone $server_port zone=family_total:1m rate=5r/s;
    limit_req_zone $remote_user zone=family_user:1m rate=60r/m;
    limit_req_zone $server_port zone=ai_total:1m rate=12r/m;
    limit_req_zone $remote_user zone=ai_user:1m rate=12r/m;
    limit_conn_zone $server_port zone=family_conn:1m;
    limit_conn_zone $server_port zone=ai_conn:1m;
    server {{
        {common(PORTS[0], family, "family", edge)}
        limit_req zone=family_total burst=60 nodelay;
        location ~ ^/(image_proxy|favicon_proxy|stats|metrics)(/|$) {{ return 404; }}
        location = / {{
            limit_req zone=family_total burst=60 nodelay;
            limit_req zone=family_user burst=8 nodelay;
            limit_conn family_conn 4;
            proxy_pass http://127.0.0.1:8080;
        }}
        location = /search {{
            limit_req zone=family_total burst=60 nodelay;
            limit_req zone=family_user burst=8 nodelay;
            limit_conn family_conn 4;
            proxy_pass http://127.0.0.1:8080;
        }}
        location / {{
            proxy_pass http://127.0.0.1:8080;
        }}
    }}
    server {{
        {common(PORTS[1], api, "ai", ai_source)}
        location = /search {{
            if ($request_method != GET) {{ return 405; }}
            if ($arg_format != json) {{ return 400; }}
            limit_req zone=ai_total burst=2 nodelay;
            limit_req zone=ai_user burst=2 nodelay;
            limit_conn ai_conn 2;
            proxy_pass_request_headers off;
            proxy_set_header Host {api};
            proxy_set_header X-Forwarded-Proto https;
            proxy_hide_header Set-Cookie;
            proxy_pass http://127.0.0.1:8080;
        }}
        location / {{ return 404; }}
    }}
}}
"""

def caddy_sites(bind, edge, family, ai_source, hashes):
    bind, edge, family, ai_source = inputs(bind, edge, family, ai_source)
    if set(hashes) != {"family1", "family2"} or not all(
            re.fullmatch(r"\$2[aby]\$10\$[./A-Za-z0-9]{53}", h) for h in hashes.values()):
        raise ValueError("invalid bcrypt credential inventory")
    def site(host, port, names):
        users = "\n".join("        " + n + " " + hashes[n] for n in names)
        return f"""{host} {{
    log {{
        output discard
    }}
    basic_auth {{
{users}
    }}
    reverse_proxy https://{bind}:{port} {{
        header_up Host {host}
        transport http {{
            versions 1.1
            tls_server_name {BACKEND_NAME}
            tls_trust_pool file /etc/caddy/tethys-search/ca.pem
        }}
    }}
}}
"""
    return site(family, PORTS[0], ("family1", "family2"))

def settings_candidate(baseline):
    """Preserve the accepted template exactly except reviewed edits."""
    marker = "use_default_settings: true\n"
    if baseline.count(marker) != 1:
        raise ValueError("unexpected baseline defaults")
    out = baseline.replace(marker, "use_default_settings:\n  engines:\n    remove:\n" +
                           "".join("      - " + name + "\n" for name in DEFERRED_GOOGLE), 1)
    # No image proxy until outbound SSRF/network gate. No query autocomplete.
    if "  image_proxy: false\n" not in out or "  limiter: false\n" not in out:
        raise ValueError("unexpected baseline security settings")
    return out + "\npreferences:\n  lock:\n    - image_proxy\n    - favicon_resolver\n    - autocomplete\n    - method\n    - query_in_title\n"
