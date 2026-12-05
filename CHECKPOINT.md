# C002 — standard SearXNG accepted

Date: 2026-12-05. C000–C002 accepted. C002P provider comparison required before C002Q. C003 waits for real Google, DuckDuckGo and Wikipedia acceptance, not their removal. Evidence: [C001](docs/acceptance/C001.md), [C002](docs/acceptance/C002.md).

## Current baseline

Debian 13.8 guest, 4 vCPU, 6 GiB allocation, 24 GB disk, standard VirtIO NIC; Docker Engine 29.10.1 and Compose 5.8.1. Project checkout /opt/tethys-search. Standard SearXNG image 2026.12.4-e734a72f5 pinned to amd64 digest aec94a68730c42e7c9466490de4ebeb32c1285fda5047dcb50db8e8686d39eb5. Loopback-only 127.0.0.1:8080, 1536 MiB container limit, local secret/config outside Git, no Valkey. Operator apply at a26ee86f01f8a837c96d5b929e0949366ca4d237 passed all gates. Root-owned receipt and independent Sentinel verify passed; no new agent sudo. Live guest checkout remains at the applied revision. No Caddy, PVE, router, inference or memory changes.

## Known limitations

- Bing and Brave returned 10 and 23 results; Google, DuckDuckGo and Wikipedia returned no results in initial individual probes. Follow-up Google forbidden, DDG CAPTCHA, Wikipedia no matching results and no corresponding error class in returned API metadata. Do not bypass CAPTCHA or access controls. Diagnose Wikipedia and provider availability at C003.
- 13 lines of the last 100 container log lines matched error/traceback heuristics; exact causes not yet independently inspected.
- General search succeeded before/after restart and recreate and via independent probe; 302–888 ms measured, not load or throughput benchmark. Core snapshot 120 MiB. Guest available RAM 5189 MiB, disk free 18510 MiB, no swap in use.
- C002 local address/listener tests do not establish remote isolation. C003 access policy and C004 fail-closed routing not yet implemented.

## Next action — C002P

Operator requires actual working Google and DuckDuckGo in addition to Wikipedia and previously working providers. The previous five-provider-only C002Q candidate is superseded as an acceptance target; do not apply the earlier command. Browser and DDGS success reported by the operator on the same LAN is relevant evidence, not proof of identical egress or backend selection. Run revision-pinned scripts/provider_probe.py apply on the authorized guest. The script compares the native engines, guest/container DNS and TLS reachability, and separately selected Google/DDG in DDGS 9.16.1 with the exact PyPI wheel hash. A working DDGS backend is also compared in the existing standard container network namespace (host filesystem and resolver configuration remain distinct). It never redirects traffic to another exit or solves challenges. It runs temporary Python dependencies unprivileged, installs Debian python3-venv only if absent, does not alter SearXNG settings/container, records a sanitized receipt and removes the temporary environment. Six additional offline tests run before probing. Independently verify the receipt without sudo. A diagnostic completion is not search acceptance.

After evidence, use the working native configuration or a reviewed, provider-specific adapter with pinned dependencies and exact provenance; no automatic substitute engine reported as Google/DDG. A persistent integration requires separate tests, license/terms review and runtime resource/security constraints. Google, DuckDuckGo and Wikipedia must individually return actual matching results on live public test queries before accepting C002Q. If a provider rejects access, report it and keep the acceptance gate open; do not disable it and declare victory. No mandatory paid API or CAPTCHA bypass. Earlier C002 baseline remains functional and untouched.

## After C002Q — C003

Prepare family UI and engine diagnosis in Git first. Review pinned SearXNG configuration and engine definitions; validate quality categories, black theme, image proxy security, authenticated browser access, independently authenticated AI ingress and rate limits. Reuse existing Caddy; no new reverse proxy container by default. Need operator-selected family DNS name and existing Caddy source/address or approved ingress design before publishing any backend port. Keep loopback-only C002 until authenticated restricted ingress and rollback are ready. Stage local changes and tests in Git, with a single revision-pinned operator command and sanitized receipt; independent read-only Sentinel verification using existing session while valid. Do not request broad agent sudo. Do not publish private topology, credentials, query contents or operational logs.

## Pending

- Host-level PVE headroom, physical link, backup and power reliability remain operator-owned.
- C003 through C010 live acceptance unexecuted.
- C004 private transit addressing, VLAN/bridge, upstream ACL and Tor tests.
- Browser/filter, reverse image providers, quick lookup, Open WebUI attachment contract and license.

## Resume instructions

Read README.md, AGENTS.md, architecture, tool contracts, roadmap, research, C001 and C002 acceptance. Continue C003 sequentially; do not redo C002 unnecessarily. Preserve inference and memory services. Update checkpoint with each accepted milestone. Record actual test evidence, residual limitations and rollback.
