"""Pure renderer. Only extends the known C003 AI server, never family routes."""
import ipaddress

BASE_TAIL="        location / { return 404; }\n    }\n}\n"
AUTH_DIR="/etc/tethys-c008-remote"
RUN="/run/tethys-c008-remote"
ROLES={
    "model":("/v1/tool","64k","64k","c008-model"),
    "consent":("/v1/consent","12m","12m","c008-consent"),
}

def location(role,host):
    path,maximum,buffer,_=ROLES[role]
    # nginx's original AI server IP ACL and satisfy all are inherited.
    # Per-location auth files override the old yuki credentials; neither
    # role's credentials can authenticate for the other role.
    return f"""        location = {path} {{
            if ($request_method != POST) {{ return 405; }}
            if ($is_args != "") {{ return 400; }}
            if ($http_transfer_encoding != "") {{ return 400; }}
            if ($http_content_encoding != "") {{ return 415; }}
            if ($content_length = "") {{ return 411; }}
            if ($content_type != "application/json") {{ return 415; }}
            auth_basic "Tethys C008 {role}";
            auth_basic_user_file {AUTH_DIR}/{role}.htpasswd;
            limit_req zone=ai_total burst=2 nodelay;
            limit_req zone=ai_user burst=2 nodelay;
            limit_conn ai_conn 2;
            client_max_body_size {maximum};
            client_body_buffer_size {buffer};
            client_body_in_file_only off;
            client_body_in_single_buffer on;
            proxy_request_buffering on;
            proxy_buffering off;
            proxy_max_temp_file_size 0;
            proxy_read_timeout 380s;
            proxy_send_timeout 15s;
            proxy_next_upstream off;
            proxy_pass_request_headers off;
            proxy_set_header Host {host};
            proxy_set_header Content-Type application/json;
            proxy_set_header Content-Length $content_length;
            proxy_set_header Connection close;
            proxy_hide_header Set-Cookie;
            proxy_pass http://unix:{RUN}/{role}.sock:;
        }}
"""

def extend_config(current,expected,host):
    if not isinstance(current,str) or not isinstance(expected,str) or current!=expected:
        raise ValueError("c003_config_drift")
    addr=ipaddress.IPv4Address(host)
    if not any(addr in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        raise ValueError("bind_address")
    if current.count(BASE_TAIL)!=1 or not current.endswith(BASE_TAIL) or "location = /v1/" in current:
        raise ValueError("c003_config_layout")
    block="".join(location(role,str(addr)) for role in ROLES)
    return current[:-len(BASE_TAIL)]+block+BASE_TAIL

# Optional product extension: never changes the existing AI renderer.
FAMILY_ROOT="/opt/tethys-search-transport/deploy/family-visual"
FAMILY_ANCHOR="        location / {\n            proxy_pass http://127.0.0.1:8080;\n        }\n"
OLD_PROXY_DENIAL="location ~ ^/(image_proxy|favicon_proxy|stats|metrics)(/|$)"
PROXY_DENIAL="location ~ ^/(image|image_proxy|favicon_proxy|stats|metrics)(/|$)"

def family_visual_config(current,expected,family):
    """Extend only the exact accepted ingress bytes; preserve AI and ACLs."""
    import re
    from .family_visual import FAMILY_PATHS
    if not isinstance(current,str) or current!=expected or current.count(FAMILY_ANCHOR)!=1 or current.count(OLD_PROXY_DENIAL)!=1 or "location = /reverse-image" in current:
        raise ValueError("family_config_drift")
    if not isinstance(family,str) or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?",family) or "." not in family or f"server_name {family};" not in current:
        raise ValueError("family_hostname")
    blocks=family_blocks(family)
    return current.replace(OLD_PROXY_DENIAL,PROXY_DENIAL,1).replace(FAMILY_ANCHOR,"".join(blocks)+FAMILY_ANCHOR,1)



def family_blocks(family):
    from .family_visual import FAMILY_PATHS
    headers="""            add_header Cache-Control "no-store" always;
            add_header Referrer-Policy "no-referrer" always;
            add_header X-Content-Type-Options "nosniff" always;
            add_header Content-Security-Policy "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'none'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'" always;
"""
    blocks=[]
    for path,name,kind in (("/reverse-image","index.html","text/html"),("/reverse-image.js","app.js","application/javascript"),("/reverse-image.css","app.css","text/css")):
        blocks.append(f"""        location = {path} {{
            if ($request_method != GET) {{ return 405; }}
            alias {FAMILY_ROOT}/{name};
            default_type {kind};
{headers}        }}
""")
    for role,path in FAMILY_PATHS.items():
        maximum="12m" if role=="consent" else "64k"
        blocks.append(f"""        location = {path} {{
            if ($request_method != POST) {{ return 405; }}
            if ($is_args != "") {{ return 400; }}
            if ($http_origin != "https://{family}") {{ return 403; }}
            if ($http_transfer_encoding != "") {{ return 400; }}
            if ($http_content_encoding != "") {{ return 415; }}
            if ($content_length = "") {{ return 411; }}
            if ($content_type != "application/json") {{ return 415; }}
            limit_req zone=family_total burst=60 nodelay;
            limit_req zone=family_user burst=8 nodelay;
            limit_conn family_conn 4;
            client_max_body_size {maximum};
            client_body_buffer_size {maximum};
            client_body_in_file_only off;
            client_body_in_single_buffer on;
            proxy_request_buffering on;
            proxy_buffering off;
            proxy_max_temp_file_size 0;
            proxy_read_timeout 380s;
            proxy_send_timeout 15s;
            proxy_next_upstream off;
            proxy_pass_request_headers off;
            proxy_set_header Host {family};
            proxy_set_header X-Tethys-Family-User $remote_user;
            proxy_set_header Content-Type application/json;
            proxy_set_header Content-Length $content_length;
            proxy_set_header Connection close;
            proxy_hide_header Set-Cookie;
            proxy_pass http://unix:{RUN}/{role}.sock:;
{headers}        }}
""")
    return blocks

def remove_ai_rate_limits(current):
    """Transform only the exact, separately verified accepted ingress.

    Preserve the historic renderer for receipt reconstruction and rollback.
    Remove the time quotas from legacy AI search and both native AI routes;
    family quotas, connection bounds, authentication and ACLs stay intact.
    """
    if not isinstance(current,str):
        raise ValueError("ai_rate_layout")
    lines={
        "    limit_req_zone $server_port zone=ai_total:1m rate=12r/m;\n":1,
        "    limit_req_zone $remote_user zone=ai_user:1m rate=12r/m;\n":1,
        "            limit_req zone=ai_total burst=2 nodelay;\n":3,
        "            limit_req zone=ai_user burst=2 nodelay;\n":3,
    }
    if any(current.count(line)!=count for line,count in lines.items()):
        raise ValueError("ai_rate_layout")
    for line in lines:
        current=current.replace(line,"")
    if "zone=ai_total" in current or "zone=ai_user" in current:
        raise ValueError("ai_rate_layout")
    return current


def integrated_family_config(current):
    """Integrate native search into the existing authenticated family server.

    Install the visual API on pre-visual installations as well as installations
    that already have it. Preserve the independent AI server and family ACL.
    """
    import re
    from .family_visual import FAMILY_PATHS
    tag='# Tethys integrated search'
    if tag in current:
        return current

    # Locate the actual family TLS server by its existing authentication and
    # native SearXNG proxy, rather than assuming a previous migration ran.
    servers=list(re.finditer(r"(?ms)^    server \{\n.*?^    \}\n",current))
    candidates=[m for m in servers if 'auth_basic "Tethys family";' in m.group() and FAMILY_ANCHOR in m.group()]
    if len(candidates)!=1:
        raise ValueError("authenticated family SearXNG server not found")
    match=candidates[0]
    family_server=match.group()
    hosts=re.findall(r"(?m)^        server_name ([a-z0-9][a-z0-9.-]*);$",family_server)
    if len(hosts)!=1 or "." not in hosts[0]:
        raise ValueError("family hostname not found")
    family=hosts[0]

    def has_location(uri):
        return re.search(r"(?m)^        location = "+re.escape(uri)+r" \{",family_server) is not None

    # Add each absent visual API independently. Both use the existing family
    # TLS identity and auth, exact Origin check, and role-specific Unix socket.
    additions=[]
    for uri in FAMILY_PATHS.values():
        if not has_location(uri):
            additions.append(next(b for b in family_blocks(family) if b.startswith("        location = "+uri+" {")))
    redirect="        location = /reverse-image { return 302 /#image; }\n"
    if has_location("/reverse-image"):
        old_page=r"(?ms)^        location = /reverse-image \{(?:[^\n]*\}\n|\n.*?^        \}\n)"
        family_server,count=re.subn(old_page,lambda _:redirect,family_server,count=1)
        if count!=1:
            raise ValueError("cannot replace old reverse-image location")
    else:
        additions.append(redirect)

    if OLD_PROXY_DENIAL in family_server:
        family_server=family_server.replace(OLD_PROXY_DENIAL,PROXY_DENIAL,1)
    elif PROXY_DENIAL not in family_server:
        additions.append("        "+PROXY_DENIAL+" { return 404; }\n")

    if 'proxy_set_header Accept-Encoding "";' not in family_server:
        anchor="        location"
        pos=family_server.index(anchor)
        family_server=family_server[:pos]+'        proxy_set_header Accept-Encoding "";\n'+family_server[pos:]
    inject=(
        '            sub_filter_once on;\n'
        """            sub_filter "</head>" '<link rel="stylesheet" href="/tethys-search.css"><script defer src="/tethys-search.js"></script></head>';\n"""
    )
    for uri in ("/","/search"):
        marker="        location = "+uri+" {\n"
        if family_server.count(marker)!=1:
            raise ValueError("native family location not found: "+uri)
        family_server=family_server.replace(marker,marker+inject,1)
    for uri,file,mime in (("/tethys-search.js","integrated.js","application/javascript"),
                          ("/tethys-search.css","integrated.css","text/css")):
        if not has_location(uri):
            additions.append(f"""        location = {uri} {{
            alias {FAMILY_ROOT}/{file};
            default_type {mime};
            add_header Cache-Control "no-cache" always;
            add_header X-Content-Type-Options nosniff always;
        }}
""")
    family_server=family_server.replace(FAMILY_ANCHOR,"        "+tag+"\n"+"".join(additions)+FAMILY_ANCHOR,1)
    return current[:match.start()]+family_server+current[match.end():]
