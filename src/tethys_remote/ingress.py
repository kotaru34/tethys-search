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
