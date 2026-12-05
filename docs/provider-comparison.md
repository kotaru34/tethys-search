# C002P — provider compatibility comparison

The previous C002Q configuration removes failing providers from default queries; it is not an acceptable final fix under the operator's requirement. Do not apply that earlier candidate until the comparison is evaluated. Required working providers include Google, DuckDuckGo, Wikipedia and the previously working engines.

DDGS is a metasearch library. Its default backend is auto, so CLI success does not prove a specific origin worked. Pin version 9.16.1 (PyPI release 2026-10-23) and verify the wheel SHA256. The probe checks the actual class selected for each explicit backend and rejects an unexpected selection or multiple engines. The temporary venv is installed and executed as an unprivileged system account with isolated environment. Transitive binary dependencies resolve at probe time and their versions are recorded; no permanent dependency lock or deployment yet.

Native SearXNG probes only known engine names from /config and count matching provenance. Compare basic DNS and TLS/HTTP access on guest and actual container, not just LAN membership. A successful DDGS backend is also tested in the existing container network namespace without changing routes or exit; the host filesystem/resolver configuration is still used in that namespace. This comparison does not establish equal public IP or equivalent browser sessions. Stop probing an individual DDGS backend after failure. No CAPTCHA solver, evasion of origin controls, alternate exit, real user query, browser cookies, or credential transfer.

Run scripts/provider_probe.py apply as operator from a clean approved revision. It runs all offline unit tests, verifies C002 health, reads the current engine inventory, probes native and DDGS engines, writes /var/lib/tethys-search/acceptance/C002P.json, checks unchanged config and container, removes temporary venv. If needed, install python3-venv from Debian's existing package source. No changes to Caddy, SSH/Sentinel, PVE, Docker project, private routes or other hosts. The receipt is root-owned and readable by the scoped agent using scripts/provider_probe.py verify. Report contains only counts, coarse error types, package versions and engine identifiers, not raw query bodies, IPs, cookies or secrets.

Diagnostic success means the comparison ran, not that any provider passed. Review observed backend selection and results before deciding on an integration. A successful direct DDGS test does not alone demonstrate an integrated SearXNG engine works.

References:
- https://pypi.org/project/ddgs/9.16.1/
- https://github.com/deedy5/ddgs/blob/main/ddgs/ddgs.py
- https://docs.searxng.org/dev/engines/online/duckduckgo.html
- https://docs.searxng.org/dev/engines/online/google.html
- https://docs.searxng.org/dev/engines/mediawiki.html
