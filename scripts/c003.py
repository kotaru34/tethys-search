#!/usr/bin/env python3
"""C003 VM-side transaction. Does not modify the existing Caddy host."""
import argparse
import base64
import grp
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse

import c002 as base
import c003_config as cfg
import upstream_candidate as upstream

STATE = Path(cfg.STATE)
EXPORT = Path("/var/lib/tethys-search/ingress-export")
DATA = Path("/var/lib/tethys-search/ingress")
UNIT = Path("/etc/systemd/system/tethys-search-ingress.service")
SERVICE = UNIT.name
SETTINGS = base.STATE / "core-config/settings.yml"
BASELINE = base.DEPLOY / "settings.wikidata.yml.example"
RECEIPT = Path("/var/lib/tethys-search/acceptance/C003.json")
GOOGLE = RECEIPT.with_name("C002G.json")
NAMES = ("family1", "family2", "yuki")
UNIT_TEXT = """[Unit]
Description=Tethys Search dedicated authenticated TLS ingress
After=network-online.target docker.service nftables.service
Wants=network-online.target docker.service
[Service]
Type=simple
RuntimeDirectory=tethys-search-ingress
RuntimeDirectoryMode=0755
ExecStartPre=/usr/bin/install -o root -g www-data -m 0640 /etc/tethys-search/ingress/family.htpasswd /run/tethys-search-ingress/family.htpasswd
ExecStartPre=/usr/bin/install -o root -g www-data -m 0640 /etc/tethys-search/ingress/ai.htpasswd /run/tethys-search-ingress/ai.htpasswd
ExecStartPre=/usr/sbin/runuser -u www-data -- /usr/bin/test -r /run/tethys-search-ingress/family.htpasswd
ExecStartPre=/usr/sbin/runuser -u www-data -- /usr/bin/test -r /run/tethys-search-ingress/ai.htpasswd
ExecStartPre=/usr/sbin/nft -f /etc/tethys-search/ingress/ingress.nft
ExecStartPre=/usr/sbin/nginx -t -c /etc/tethys-search/ingress/nginx.conf
ExecStart=/usr/sbin/nginx -c /etc/tethys-search/ingress/nginx.conf -g 'daemon off;'
Restart=on-failure
RestartSec=3
MemoryMax=192M
TasksMax=32
LimitNOFILE=1024
PrivateTmp=yes
ProtectHome=yes
NoNewPrivileges=yes
[Install]
WantedBy=multi-user.target
"""
EXCEPTIONS = (base.GateError, OSError, ValueError, KeyError, TypeError, RuntimeError,
              subprocess.TimeoutExpired, http.client.HTTPException)

def require(condition, label):
    base.require(condition, label)

def run(args, timeout=90, data=None):
    p = subprocess.run(args, input=data, capture_output=True, timeout=timeout)
    require(p.returncode == 0, Path(args[0]).name + " failed (exit " + str(p.returncode) + ")")
    return p.stdout

def system(*args):
    return run(["systemctl", *args])

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def safe_receipt(path):
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022
            and s.st_size <= 65536, "untrusted receipt")
    return json.loads(path.read_text())

def atomic(path, data, mode=0o600, uid=0, gid=0):
    if isinstance(data, str):
        data = data.encode()
    fd, tmp = tempfile.mkstemp(prefix=".c003-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchmod(f.fileno(), mode)
            os.fchown(f.fileno(), uid, gid)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def write_settings(data):
    s = SETTINGS.lstat()
    require(stat.S_ISREG(s.st_mode), "settings not regular")
    atomic(SETTINGS, data, stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid)

def preflight(args, resume=False):
    require(os.geteuid() == 0, "operator sudo required")
    revision = base.check_target()
    report = safe_receipt(GOOGLE)
    require(report.get("revision") == "a364057dc6a93512390afbcab4970cbe13d19efc"
            and report.get("status") == "google_unresolved"
            and report.get("production_unchanged") is True
            and report.get("image") == base.image_ref(), "C002G baseline evidence missing")
    require(SETTINGS.read_bytes() == BASELINE.read_bytes(), "active settings differ from accepted template")
    if not resume:
        require(not any(p.exists() or p.is_symlink() for p in (STATE, EXPORT, DATA, UNIT, RECEIPT)),
                "C003 state already exists; inspect receipt or use explicit rollback")
    require(shutil.disk_usage("/").free >= 3 * 1024**3, "less than 3 GiB disk free")
    edge = cfg.private_ipv4(args.caddy_ip)
    routes = json.loads(run(["ip", "-j", "-4", "route", "get", edge]))
    require(len(routes) == 1, "ambiguous Caddy route")
    selected = routes[0].get("prefsrc")
    bind = args.bind_ip or selected
    require(bind == selected, "bind address must be the current route source toward Caddy")
    values = cfg.inputs(bind, edge, args.family_host, args.ai_source_ip)
    ai_routes = json.loads(run(["ip", "-j", "-4", "route", "get", values[3]]))
    require(len(ai_routes) == 1 and ai_routes[0].get("prefsrc") == bind,
            "AI route does not use selected VM address")
    require(shutil.which("nft") and shutil.which("openssl"), "nftables/openssl unavailable")
    for p in cfg.PORTS:
        require(not run(["ss", "-H", "-ltn", "sport", "=", ":" + str(p)]).strip(),
                "ingress port already in use")
    if not resume:
        require(subprocess.run(["nft", "list", "table", "inet", "tethys_c003"],
                               capture_output=True).returncode != 0, "C003 firewall table already exists")
    base.smoke.ready()
    base.inspect_core()
    p = run([sys.executable, str(base.ROOT / "scripts/offline_check.py")], timeout=60)
    summary = json.loads(p)
    require(summary["status"] == "passed", "offline suite failed")
    return revision, values, summary

def install_nginx():
    # The dedicated service must not replace or reconfigure an existing nginx.
    active = subprocess.run(["systemctl", "is-active", "--quiet", "nginx.service"]).returncode == 0
    require(not active, "existing nginx service active; no automatic changes")
    if not Path("/usr/sbin/nginx").exists():
        # Prevent Debian package postinst from opening its default :80 listener.
        system("mask", "nginx.service")
        run(["apt-get", "update"], timeout=180)
        run(["apt-get", "install", "-y", "--no-install-recommends", "nginx", "apache2-utils"], timeout=300)
    enabled = subprocess.run(["systemctl", "is-enabled", "nginx.service"], capture_output=True).stdout.strip()
    require(enabled in (b"masked", b"disabled", b"static", b"not-found"),
            "distribution nginx service must not be enabled")
    require(Path("/usr/sbin/nginx").exists(), "nginx unavailable")
    if not shutil.which("htpasswd"):
        run(["apt-get", "install", "-y", "--no-install-recommends", "apache2-utils"], timeout=180)

def certificate(bind):
    # Local private CA with one backend leaf; only the CA certificate is exported.
    run(["openssl", "req", "-x509", "-newkey", "rsa:3072", "-nodes", "-sha256",
         "-days", "1095", "-subj", "/CN=Tethys Search C003 local CA",
         "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign",
         "-keyout", str(STATE/"ca.key"), "-out", str(STATE/"ca.pem")])
    run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
         "-subj", "/CN=" + cfg.BACKEND_NAME,
         "-keyout", str(STATE/"server.key"), "-out", str(STATE/"server.csr")])
    atomic(STATE/"server.ext", "basicConstraints=critical,CA:FALSE\n"
           "keyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n"
           "subjectAltName=DNS:" + cfg.BACKEND_NAME + ",IP:127.0.0.1,IP:" + bind + "\n")
    run(["openssl", "x509", "-req", "-in", str(STATE/"server.csr"), "-CA", str(STATE/"ca.pem"),
         "-CAkey", str(STATE/"ca.key"), "-CAcreateserial", "-out", str(STATE/"server.pem"),
         "-days", "365", "-sha256", "-extfile", str(STATE/"server.ext")])
    run(["openssl", "verify", "-CAfile", str(STATE/"ca.pem"), str(STATE/"server.pem")])

def make_files(values):
    www = grp.getgrnam("www-data").gr_gid
    STATE.mkdir(mode=0o750)
    os.chown(STATE, 0, www)
    STATE.chmod(0o750)
    DATA.mkdir(mode=0o750)
    for n in ("body", "proxy"):
        p = DATA/n
        p.mkdir(mode=0o700)
        os.chown(p, __import__("pwd").getpwnam("www-data").pw_uid, www)
    DATA.chmod(0o755)
    EXPORT.mkdir(mode=0o700)
    passwords = {n: secrets.token_urlsafe(27) for n in NAMES}
    hashes = {}
    for role, names in (("family", NAMES[:2]), ("ai", NAMES[2:])):
        lines = []
        for n in names:
            line = run(["htpasswd", "-n", "-i", "-B", "-C", "10", n],
                       data=(passwords[n] + "\n").encode()).decode().strip()
            name, hashed = line.split(":", 1)
            require(name == n and hashed.startswith(("$2y$10$", "$2b$10$", "$2a$10$")), "bcrypt generation failed")
            hashes[n] = hashed
            lines.append(line)
        atomic(STATE/(role+".htpasswd"), "\n".join(lines)+"\n", 0o640, gid=www)
    atomic(STATE/"initial-credentials.json", json.dumps(passwords, indent=2)+"\n")
    atomic(STATE/"operator.json", json.dumps(dict(zip(("bind", "edge", "family", "ai_source"), values)))+"\n")
    certificate(values[0])
    atomic(STATE/"nginx.conf", cfg.nginx_config(*values))
    atomic(STATE/"ingress.nft", cfg.nft_rules(values[0], values[1], values[3]))
    atomic(EXPORT/"ca.pem", (STATE/"ca.pem").read_bytes(), 0o600)
    atomic(EXPORT/"sites.caddy", cfg.caddy_sites(*values, {n:hashes[n] for n in NAMES[:2]}), 0o600)
    atomic(EXPORT/"SHA256SUMS", "".join(digest(EXPORT/n)+"  "+n+"\n" for n in ("ca.pem", "sites.caddy")), 0o600)
    atomic(UNIT, UNIT_TEXT, 0o644)
    return passwords

def request(port, host, path, auth=None, method="GET", body=None, edge=False, ca=None):
    ctx = ssl.create_default_context(cafile=str(ca) if ca else (None if edge else str(STATE/"ca.pem")))
    conn = http.client.HTTPSConnection(host if edge else "127.0.0.1", 443 if edge else port,
                                      timeout=40, context=ctx)
    headers = {"Host": host, "Connection": "close", "User-Agent": "Tethys-C003-acceptance"}
    if auth:
        headers["Authorization"] = "Basic " + base64.b64encode((":".join(auth)).encode()).decode()
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        data = resp.read(4*1024*1024+1)
        require(len(data) <= 4*1024*1024, "smoke response too large")
        return resp.status, resp.getheader("Content-Type",""), data
    finally:
        conn.close()

def expect_status(actual, expected, label):
    require(actual == expected, f"{label}: expected HTTP {expected}, got {actual}")

def ingress_smoke(values, passwords, edge=False, ca=None, rate=True):
    api, _, family, _ = values
    f1, f2, ai = [(n, passwords[n]) for n in NAMES]
    def get(port, host, path, auth=None):
        return request(port, host, path, auth, edge=edge, ca=ca)
    query = "/search?" + urllib.parse.urlencode({"q":"FreeBSD documentation","engines":"bing","format":"json","language":"en"})
    expect_status(get(cfg.PORTS[0], family, "/")[0], 401, "anonymous family access")
    expect_status(get(cfg.PORTS[0], family, "/", ai)[0], 401, "AI credential on family UI")
    for auth in (f1, f2):
        s, kind, html = get(cfg.PORTS[0], family, "/", auth)
        expect_status(s, 200, "authorized family UI")
        require("text/html" in kind and b"Tethys Search" in html,
                "family HTML/auth gate failed")
    s, kind, html = get(cfg.PORTS[0], family, "/preferences", f2)
    expect_status(s, 200, "family preferences")
    require("text/html" in kind, "preferences endpoint unavailable")
    expect_status(get(cfg.PORTS[0], family, "/image_proxy", f1)[0], 404, "image proxy block")
    if edge:
        return {"family_accounts":2, "anonymous_denied":True, "cross_role_denied":True,
                "preferences_html":True, "image_proxy_blocked":True}
    expect_status(get(cfg.PORTS[1], api, "/preferences", ai)[0], 404, "AI path isolation")
    expect_status(get(cfg.PORTS[1], api, query)[0], 401, "anonymous AI search")
    expect_status(get(cfg.PORTS[1], api, query, f1)[0], 401, "family credential on AI API")
    s, kind, raw = get(cfg.PORTS[1], api, query, ai)
    expect_status(s, 200, "authorized AI JSON")
    require("application/json" in kind, "authenticated AI JSON gate failed")
    rows = json.loads(raw).get("results", [])
    require(any(isinstance(r, dict) and (r.get("engine") == "bing" or "bing" in r.get("engines", []))
                for r in rows), "AI endpoint lacks Bing provenance")
    if rate:
        # Anonymous requests only: no extra upstream queries during the rate test.
        statuses = [get(cfg.PORTS[1], api, query)[0] for _ in range(6)]
        require(429 in statuses and set(statuses) <= {401,429}, "AI rate limit gate failed")
    return {"family_accounts": 2, "ai_accounts": 1, "anonymous_denied": True,
            "cross_role_denied": True, "preferences_html": True,
            "image_proxy_blocked": True, "ai_json_results": len(rows),
            "ai_rate_limit_observed": rate}

# Exactly one fixed public query per vertical; no automatic retries or substitutions.
CATEGORY_PROBES = (
    ("wiki", "wikipedia", "FreeBSD"),
    ("git", "github", "WireGuard"),
    ("tech", "arch linux wiki", "systemd-networkd"),
    ("science", "arxiv", "attention is all you need"),
    ("image", "bing images", "European robin"),
    ("video", "bing videos", "FreeBSD installation"),
    ("news", "bing news", "European Space Agency"),
    ("packages", "pypi", "requests"),
    ("community", "hackernews", "SQLite"),
)

def category_probes(names):
    results = []
    for category, engine, query in CATEGORY_PROBES:
        if engine not in names:
            row = {"engine":engine,"status":"not_loaded"}
        else:
            try:
                row = upstream.web_probe(engine,query)
            except EXCEPTIONS as exc:
                row = {"engine":engine,"status":"probe_failed","error_type":type(exc).__name__}
        results.append(dict(category=category,**row))
    return results

def restore_core():
    require((STATE/"settings.before").read_bytes() == BASELINE.read_bytes(), "rollback backup differs")
    expected = cfg.settings_candidate(BASELINE.read_text()).encode()
    require(SETTINGS.read_bytes() in (expected, BASELINE.read_bytes()), "unexpected active settings")
    if SETTINGS.read_bytes() != BASELINE.read_bytes():
        write_settings((STATE/"settings.before").read_bytes())
        base.compose("restart", "core", timeout=90)
    base.smoke.ready()
    base.inspect_core()

RECOVERY_REVISION = "41a5b116f9ed34c6df31bce7d47b3eb41c7bd48f"
AUTH_RECOVERY_REVISION = "5f45c5e863ed6f712a9cbf614bdcd81542f1d4fa"

def supported_recovery(old):
    first = old.get("revision") == RECOVERY_REVISION and old.get("error_type") == "ConnectionRefusedError"
    second = (old.get("revision") == AUTH_RECOVERY_REVISION and old.get("error_type") == "GateError"
              and old.get("reason") == "AI credentials accepted by family UI")
    return (first or second) and old.get("status") == "failed" and old.get("failed_stage") == "local_acceptance" and old.get("core_restored") is True

def legacy_unit():
    return "\n".join(line for line in UNIT_TEXT.split("\n") if not line.startswith(("RuntimeDirectoryMode=", "ExecStartPre=/usr/bin/install ", "ExecStartPre=/usr/sbin/runuser ")))

def legacy_nginx(values):
    return cfg.nginx_config(*values).replace("auth_basic_user_file " + cfg.AUTH_RUNTIME, "auth_basic_user_file " + cfg.STATE)

def recover_state():
    """Only resume the operator's specifically recorded, restored C003 attempt."""
    old = safe_receipt(RECEIPT)
    require(supported_recovery(old) and old.get("image") == base.image_ref(),
            "not the supported restored C003 attempt")
    for path in (STATE, EXPORT, DATA):
        st = path.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
                "unsafe retained C003 directory")
    for path in (UNIT, STATE/"operator.json", STATE/"settings.before", STATE/"secret.sha256",
                 STATE/"nginx.conf", STATE/"ingress.nft", STATE/"initial-credentials.json",
                 STATE/"family.htpasswd", STATE/"ai.htpasswd", STATE/"ca.pem", STATE/"server.pem",
                 STATE/"server.key", EXPORT/"ca.pem", EXPORT/"sites.caddy", EXPORT/"SHA256SUMS"):
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022
                and st.st_size <= 1024*1024, "unsafe retained C003 file")
    require((STATE/"settings.before").read_bytes() == BASELINE.read_bytes()
            and SETTINGS.read_bytes() == BASELINE.read_bytes(), "core not restored to baseline")
    require(digest(base.STATE/"secret.env") == (STATE/"secret.sha256").read_text().strip(),
            "core secret changed")
    p = json.loads((STATE/"operator.json").read_text())
    values = cfg.inputs(p["bind"],p["edge"],p["family"],p["ai_source"])
    require((STATE/"nginx.conf").read_text() == legacy_nginx(values)
            and (STATE/"ingress.nft").read_text() == cfg.nft_rules(values[0],values[1],values[3])
            and UNIT.read_text() == legacy_unit(), "retained ingress configuration differs")
    passwords = json.loads((STATE/"initial-credentials.json").read_text())
    require(set(passwords) == set(NAMES) and all(isinstance(v,str) and len(v)>=32 for v in passwords.values()),
            "invalid retained credential inventory")
    hashes = dict(line.split(":",1) for line in (STATE/"family.htpasswd").read_text().splitlines())
    require((EXPORT/"sites.caddy").read_text() == cfg.caddy_sites(*values,hashes)
            and (EXPORT/"ca.pem").read_bytes() == (STATE/"ca.pem").read_bytes(),
            "retained edge bundle differs")
    require(subprocess.run(["systemctl","is-active","--quiet",SERVICE],capture_output=True).returncode != 0,
            "ingress is already active")
    args = argparse.Namespace(bind_ip=values[0],caddy_ip=values[1],family_host=values[2],ai_source_ip=values[3])
    return args, old, passwords

def wait_ingress(timeout=20):
    # Type=simple reports active before nginx has bound its listening sockets.
    # Retry only local TCP readiness, never an upstream query or a failed auth gate.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready = True
        for port in cfg.PORTS:
            try:
                with socket.create_connection(("127.0.0.1",port),timeout=1):
                    pass
            except OSError:
                ready = False
        if ready and system("is-active", SERVICE).strip() == b"active":
            return
        time.sleep(0.25)
    raise base.GateError("nginx local TCP readiness timed out")

def ingress_diagnostics():
    # Report only fixed systemd fields and classified startup errors, not raw logs.
    fields = ("ActiveState","SubState","Result","ExecMainCode","ExecMainStatus","NRestarts")
    result = {}
    try:
        for field in fields:
            value = system("show",SERVICE,"-p",field,"--value").decode().strip()
            if value and all(c.isalnum() or c in "-_" for c in value):
                result[field] = value[:64]
        raw = run(["journalctl","-u",SERVICE,"-b","-n","80","--no-pager","-o","cat"]).decode(errors="replace").lower()
        markers = ("permission denied","address already in use","cannot assign requested address",
                   "failed to start","main process exited","emerg","configuration file",
                   "start request repeated too quickly","failed with result")
        result["journal_classes"] = [m for m in markers if m in raw]
    except EXCEPTIONS:
        result["diagnostic_incomplete"] = True
    return result

def apply(args, resume=False):
    old = None
    if resume:
        args, old, passwords = recover_state()
    revision, values, summary = preflight(args,resume)
    if resume:
        archive = STATE/("failed-C003-"+old["revision"][:7]+".json")
        require(not archive.exists() and not archive.is_symlink(),"recovery already attempted")
        atomic(archive,json.dumps(old,sort_keys=True)+"\n")
    base.RECEIPT = RECEIPT
    report = {"checkpoint":"C003", "revision":revision, "image":base.image_ref(),
              "status":"in_progress", "offline_tests":summary}
    if resume:
        report["resumed_from"] = old["revision"]
        report["previous_ingress_diagnostics"] = ingress_diagnostics()
    base.save_receipt(report)
    stage = "nginx_install"
    made = False
    changed = False
    try:
        install_nginx()
        stage = "render"
        made = True
        if not resume:
            passwords = make_files(values)
            atomic(STATE/"settings.before", SETTINGS.read_bytes())
            atomic(STATE/"secret.sha256", digest(base.STATE/"secret.env")+"\n")
        else:
            atomic(STATE/"nginx.conf", cfg.nginx_config(*values))
            atomic(UNIT, UNIT_TEXT, 0o644)
        Path("/run/tethys-search-ingress").mkdir(mode=0o755, exist_ok=True)
        run(["/usr/sbin/nginx", "-t", "-c", str(STATE/"nginx.conf")])
        run(["nft", "-c", "-f", str(STATE/"ingress.nft")])
        stage = "core_settings"
        write_settings(cfg.settings_candidate(BASELINE.read_text()))
        changed = True
        base.compose("restart", "core", timeout=90)
        base.smoke.ready()
        base.inspect_core()
        inv = upstream.quality.get_json("/config")
        names = {r["name"] for r in inv["engines"]}
        require(not names.intersection(cfg.DEFERRED_GOOGLE), "deferred Google engines remain loaded")
        require({"bing","duckduckgo","brave","wikipedia","wikidata"} <= names, "accepted engine missing")
        report["controls"] = [upstream.web_probe(e, "FreeBSD documentation") for e in ("bing","duckduckgo","brave")]
        require(all(r["status"] == "ok" for r in report["controls"]), "accepted engine regression")
        report["categories"] = category_probes(names)
        require(report["categories"][0]["status"] == "ok", "accepted Wikipedia regression")
        require(digest(base.STATE/"secret.env") == (STATE/"secret.sha256").read_text().strip(),
                "core secret changed")
        stage = "ingress_start"
        system("daemon-reload")
        system("enable", "--now", SERVICE)
        wait_ingress()
        stage = "local_acceptance"
        report["ingress"] = ingress_smoke(values, passwords)
        base.inspect_core()
        report["status"] = "vm_ready_edge_pending"
        report["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        base.save_receipt(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        print("Private family edge bundle (bcrypt hashes; transfer securely): /var/lib/tethys-search/ingress-export")
        print("AI trust anchor: copy only ca.pem to the approved AI host; keep TLS verification enabled.")
        print("Initial passwords (root-only; never paste into chat): /etc/tethys-search/ingress/initial-credentials.json")
        return 0
    except EXCEPTIONS as exc:
        report.update(status="failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,base.GateError):
            report["reason"] = str(exc)
        if made:
            report["ingress_diagnostics"] = ingress_diagnostics()
            subprocess.run(["systemctl","disable","--now",SERVICE],capture_output=True,timeout=60)
            # Retain dedicated firewall drop rules and evidence on failure.
        if changed:
            try:
                restore_core()
                report["core_restored"] = True
            except EXCEPTIONS:
                report["core_restored"] = False
        base.save_receipt(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 1

def verify():
    report = safe_receipt(RECEIPT)
    require(report["revision"] == base.check_target(), "receipt revision mismatch")
    base.smoke.ready()
    base.nonloopback_closed()
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"] in ("vm_ready_edge_pending","edge_checked") else 1

def verify_edge(args):
    require(os.geteuid()==0, "operator sudo required for initial credentials")
    base.RECEIPT = RECEIPT
    report = safe_receipt(RECEIPT)
    require(report["revision"] == base.check_target() and report["status"] in
            ("vm_ready_edge_pending","edge_checked"), "VM stage not accepted")
    p = json.loads((STATE/"operator.json").read_text())
    values = cfg.inputs(p["bind"],p["edge"],p["family"],p["ai_source"])
    passwords = json.loads((STATE/"initial-credentials.json").read_text())
    report["edge"] = ingress_smoke(values,passwords,edge=True,ca=args.edge_ca,rate=False)
    report["status"] = "edge_checked"
    # Independent negative source, browsers and category quality remain external gates.
    base.save_receipt(report)
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0

def rollback():
    require(os.geteuid()==0,"operator sudo required")
    base.check_target()
    require(STATE.is_dir() and UNIT.is_file(), "no managed C003 ingress")
    system("disable","--now",SERVICE)
    require(not any(run(["ss","-H","-ltn","sport","=",":"+str(p)]).strip() for p in cfg.PORTS),
            "ingress listener still present")
    if (STATE/"settings.before").exists():
        restore_core()
    # Do not delete other firewall tables, credentials, backups or packages.
    if subprocess.run(["nft","list","table","inet","tethys_c003"],capture_output=True).returncode==0:
        run(["nft","delete","table","inet","tethys_c003"])
    base.RECEIPT = RECEIPT
    report = safe_receipt(RECEIPT)
    report["status"] = "rolled_back"
    base.save_receipt(report)
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action",required=True)
    a = sub.add_parser("apply")
    a.add_argument("--caddy-ip",required=True)
    a.add_argument("--bind-ip")
    a.add_argument("--family-host",required=True)
    a.add_argument("--ai-source-ip",required=True)
    sub.add_parser("retry")
    sub.add_parser("verify")
    e = sub.add_parser("verify-edge")
    e.add_argument("--edge-ca",type=Path)
    sub.add_parser("rollback")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        return {"apply":lambda:apply(args),"retry":lambda:apply(args,True),"verify":verify,
                "verify-edge":lambda:verify_edge(args),"rollback":rollback}[args.action]()
    except EXCEPTIONS as exc:
        print("C003_FAILED",type(exc).__name__,str(exc) if isinstance(exc,base.GateError) else "",flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())
