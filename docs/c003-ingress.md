# C003 — authenticated standard family UI and AI ingress

Operator explicitly deferred Google on 2026-12-06. C002G evidence remains in CHECKPOINT; no Google success claimed. Native pinned source 8db8dcca1 lists nine Google engine names, removed from runtime defaults for C003, not retried. Other providers may have independent upstream relationships; provenance remains the actual selected SearXNG engine.

## Design

Existing Caddy handles family client TLS and bcrypt Basic Auth only. AI uses the VM's private IPv4 address directly with a separate bcrypt identity; no AI DNS record or Caddy route. A dedicated, small nginx process on the Search VM is an admission/limit layer (not a second Caddy, no new database or container). SearXNG stays published on 127.0.0.1:8080, same Compose image, secret and cache. nginx listens only on the VM's explicit IPv4 address and loopback: family TLS 18443 and AI TLS 18444. A dedicated nftables input table permits only the explicitly selected Caddy source on 18443 and explicitly selected AI source on 18444 (plus local loopback), and nginx repeats the per-port peer-IP ACL and role authentication. The accepted existing firewall is not flushed or weakened; if an existing policy blocks Caddy, the operator must review a narrow source-specific allowance. This is ingress isolation, not C004 egress isolation. The loopback backend is trusted-local only.

The edge checks a VM-generated private CA, not tls_insecure_skip_verify; the backend certificate contains the VM IP as an IP SAN and the AI client trusts the same CA directly. The backend key stays on the VM. Family credentials are checked at both layers, while yuki is checked only at the VM. Distinct family1/family2 and yuki identities use random passwords and bcrypt cost 10. nginx strips Authorization on upstream requests; AI forwards no incoming cookie/headers and hides Set-Cookie. AI only exposes GET /search?format=json, not general UI or proxying; this is a temporary standard raw search endpoint, not the C008 MCP API and not private/Tor. Human UI retains native cookie preferences, black theme and POST default. Family credentials do not authenticate to AI and vice versa.

Initial rate budgets: family total 5 requests/s (burst 60 for UI assets), each family identity 60/min on / and /search (burst 8), four simultaneous search requests across family; AI total and per-account 12/min (burst 2), two simultaneous AI searches. 429 on admission overflow, no retry/fallback. These are ingress admission budgets, not a proven QoS guarantee on upstream provider pools or a per-client abuse proof. Caddy authenticates family users before reaching the backend; two bcrypt checks for family requests cost CPU, measure on the actual VM. nginx memory ceiling 192 MiB, one worker; system nginx service masked before package installation if absent, never replace an active unrelated nginx. No Valkey: rate limits are enforced at controlled ingress instead of SearXNG's bot limiter. Existing package manager installs nginx and apache2-utils only as needed. Caddy must support basic_auth and tls_trust_pool file; validate actual version and config before reload.

## VM batch (operator)

Use the exact reviewed commit from the checkpoint. Run in root-owned /opt/tethys-search, with sudo git fetch/merge --ff-only. Supply actual Caddy and AI TCP source IPv4 addresses, one operator-selected family DNS name, and optionally the VM bind IPv4 (otherwise derived from route toward Caddy). Both routes must select the same local source address. Determine the AI source by running ip -4 route get <search-VM-IP> on the actual AI client/network namespace; do not authorize a subnet or a guessed address. No private addresses or domain names are tracked.

```sh
sudo python3 /opt/tethys-search/scripts/c003.py apply \
  --caddy-ip <actual-Caddy-source-IPv4> \
  --family-host <family-DNS-name> --ai-source-ip <actual-AI-source-IPv4>
```

This checks C002G receipt, clean trusted checkout, exact accepted settings/image/loopback, disk/ports and existing firewall scope, offline tests; installs ingress dependencies if needed; generates a private CA and bcrypt accounts; validates nginx and nft syntax before changing core settings; restarts only core on the pinned image and checks the accepted controls; probes nine non-Google verticals once (reports partial results without fabricating acceptance); starts dedicated ingress; tests TLS, authentication for two users and separate AI, 401/404/429, real Bing JSON, and unchanged core secret/port. On managed failure stops ingress, attempts to restore prior core settings, retains scoped firewall and sanitized evidence. Does not change Caddy or DNS by itself. Receipt: /var/lib/tethys-search/acceptance/C003.json. A VM-ready receipt is not C003 completion.

For the specific first operator attempt at 41a5b116f9ed34c6df31bce7d47b3eb41c7bd48f, which failed local acceptance with ConnectionRefusedError and restored the core, use the reviewed recovery revision and `sudo python3 scripts/c003.py retry`. This refuses other failed attempts or changed retained configuration, uses the same credentials, certificate, and selected addresses, archives the original receipt under the protected state directory, and waits up to 20 seconds for local listener readiness before starting HTTP checks. A failed gate returns classified systemd fields and journal markers only; it attempts the same core rollback. A failed retry requires diagnosis, not automatic repetition. The second known attempt at 5f45c5e863ed6f712a9cbf614bdcd81542f1d4fa failed the family cross-role HTTP status gate while nginx was running and core restored. The revised retry accepts exactly that receipt, checks the old configuration, updates the unit and nginx paths, and stages root:www-data 0640 bcrypt files in the systemd runtime directory with readability checks before nginx starts. The private configuration parent remains 0700; only hashes are readable by the worker, not passwords or TLS keys. Gates now include the actual HTTP status. No arbitrary retry or manual chmod of private state.

Root-only credentials: /etc/tethys-search/ingress/initial-credentials.json. Store in a password manager; do not print into Sentinel/chat or copy to Caddy; delete plaintext after edge checks and secure delivery. Only family bcrypt hashes are exported in /var/lib/tethys-search/ingress-export (root-only) along with the CA certificate and SHA256SUMS. Transfer these three files securely to a protected directory on the Caddy CT using authenticated operator SSH/console, never Git. The CA private key and server key stay on Search VM. Verify bundle hashes after transfer; the checksum is not a signature, trust the transport. Backend cert expires in 365 days; CA expires in 1095 days; rotation procedure is still operator-owned. Adding/revoking accounts requires synchronized bcrypt files at both layers and a validated Caddy reload; account lifecycle automation is not yet implemented.

## Existing Caddy CT batch

Configure the selected family DNS record to the existing Caddy endpoint per existing DNS/TLS policy; no guessed DNS or public listener changes. The generated site file uses ordinary Caddy automatic HTTPS (valid names and DNS); for internal-only PKI or nonstandard site layout the operator must explicitly adapt and validate the TLS policy. Check existing sites do not already use these names. Use the same reviewed c003_edge.py source on the CT, with the protected transferred bundle. The helper supports the usual root-owned /etc/caddy/Caddyfile and active caddy.service running as caddy; refuses unknown layouts. It installs protected bundle, appends one absolute import, validates the complete candidate, checks for concurrent edits, atomically replaces config and reloads (no restart). If reload fails, restores prior config and tries to reload it. It does not modify existing sites or Caddy global options.

```sh
sudo python3 /path/to/reviewed/c003_edge.py apply --bundle /root/c003-edge-bundle
```

Site access logs are discarded at both admission layers; Caddy runtime error logs and native SearXNG errors may still contain request details, inspect redaction locally before wider use. Never relay raw logs. No TLS verification bypass. Any conflicting Caddyfile, Caddy module or DNS error is a failed edge gate, not permission to weaken security.

Back on Search VM, run:

```sh
sudo python3 /opt/tethys-search/scripts/c003.py verify-edge
```

Use --edge-ca /path/to/operator-trusted-root.pem for existing internal CA; never use -k. Local test verifies family access via DNS/TLS from the Search VM. AI loopback admission is tested during apply, but the actual AI host still needs a direct TLS test. Verify from the AI host using the VM-generated public ca.pem (transfer securely, never the CA private key):

```sh
curl --cacert /path/to/ca.pem --user yuki --get \
  --data-urlencode 'q=FreeBSD documentation' --data 'format=json' \
  --data 'engines=bing' https://<search-VM-IP>:18444/search
```

curl prompts for the password; never include it in the command, relay or chat. Verify from unrelated peers that both ports and :8080 are closed; Caddy must not reach 18444 and the AI host must not reach 18443 directly; from a family browser check both accounts, separate profiles/preferences, language, safe search, CSS, category tabs, search POST, result links and TLS. Vivaldi custom engine: add https://<family-DNS-name>/search?q=%s (GET search URL may appear in browser history; use UI POST for normal search, browser prompts for Basic Auth). AI direct GET uses authenticated TLS on the standard overlay; this does not select the private/Tor egress profile. Use a distinct secret stored outside model prompt.

## Deferred items and acceptance boundaries

- Image/favicons: pinned webapp image_proxy verifies HMAC and has a content-length check, but follows redirects with no explicit per-hop IP deny in that function. Do not equate signed URLs with full SSRF protection. Keep image_proxy false, lock preference, block image_proxy/favicon_proxy endpoints at ingress. Native thumbnail URLs may contact external hosts directly from browsers; no claim of image privacy. Enable image proxy only after C004/C005 verified destination/DNS/redirect policy. Reverse-image input remains C006.
- Hostnames plugin supports remove/high_priority/low_priority and replacement; no operator-selected domain lists yet, no arbitrary global suppression. Keep stock ranking and native engine preferences until chosen rules are supplied. Semantic AI allowlists and profile routing remain C004/C008. Category probes measure one provider each and do not imply aggregate quality.
- No Valkey deployed; native limiter off, controlled ingress only. No untested public anonymous access. No privacy/SSRF/egress claim. Full C003 acceptance remains open until remote source denial, direct AI TLS/auth, independent browser/TLS verification, category quality review and deferred image decision.
- Review resources under concurrent real family/AI load in C009. Do not enable more providers to conceal a failure.

Rollback: first remove managed edge import using reviewed c003_edge.py rollback (requires Caddyfile unchanged since apply; otherwise remove just the managed import after review, validate and reload). On Search VM sudo python3 /opt/tethys-search/scripts/c003.py rollback stops dedicated service, verifies ports closed, restores exact previous core template/pinned service and deletes only C003 nft table. Leaves protected state and evidence; never deletes credentials or cache automatically. A repeated apply refuses existing state until operator diagnoses/archives it.

References checked against actual upstream pin and current docs: https://docs.searxng.org/admin/settings/settings.html ; https://docs.searxng.org/admin/settings/settings_server.html ; https://docs.searxng.org/dev/plugins/hostnames.html ; https://caddyserver.com/docs/caddyfile/directives/basic_auth ; https://caddyserver.com/docs/caddyfile/directives/reverse_proxy ; https://nginx.org/en/docs/http/ngx_http_auth_basic_module.html ; https://nginx.org/en/docs/http/ngx_http_limit_req_module.html ; https://www.netfilter.org/projects/nftables/manpage.html .
