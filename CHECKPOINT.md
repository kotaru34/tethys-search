# C002 — standard SearXNG accepted

Date: 2026-12-05. C000–C002 accepted. C002Q search quality repair candidate prepared; C003 waits for C002Q live acceptance. Evidence: [C001](docs/acceptance/C001.md), [C002](docs/acceptance/C002.md).

## Current baseline

Debian 13.8 guest, 4 vCPU, 6 GiB allocation, 24 GB disk, standard VirtIO NIC; Docker Engine 29.10.1 and Compose 5.8.1. Project checkout /opt/tethys-search. Standard SearXNG image 2026.12.4-e734a72f5 pinned to amd64 digest aec94a68730c42e7c9466490de4ebeb32c1285fda5047dcb50db8e8686d39eb5. Loopback-only 127.0.0.1:8080, 1536 MiB container limit, local secret/config outside Git, no Valkey. Operator apply at a26ee86f01f8a837c96d5b929e0949366ca4d237 passed all gates. Root-owned receipt and independent Sentinel verify passed; no new agent sudo. Live guest checkout remains at the applied revision. No Caddy, PVE, router, inference or memory changes.

## Known limitations

- Bing and Brave returned 10 and 23 results; Google, DuckDuckGo and Wikipedia returned no results in initial individual probes. Follow-up Google forbidden, DDG CAPTCHA, Wikipedia no matching results and no corresponding error class in returned API metadata. Do not bypass CAPTCHA or access controls. Diagnose Wikipedia and provider availability at C003.
- 13 lines of the last 100 container log lines matched error/traceback heuristics; exact causes not yet independently inspected.
- General search succeeded before/after restart and recreate and via independent probe; 302–888 ms measured, not load or throughput benchmark. Core snapshot 120 MiB. Guest available RAM 5189 MiB, disk free 18510 MiB, no swap in use.
- C002 local address/listener tests do not establish remote isolation. C003 access policy and C004 fail-closed routing not yet implemented.

## Next action — C002Q

See [search quality diagnosis and repair](docs/search-quality.md). Apply the approved revision using `scripts/search_quality.py apply` as operator, then independent unprivileged `verify` via Sentinel. Four verified search engines enabled explicitly, Wikipedia via MediaWiki, failed engines removed from default queries without falsifying provenance. Seven added regression tests (17 total) run before migration. Candidate and new tests not executed yet. Roll back automatically to the previously known configuration if migration gates fail. Google/DDG origin restrictions remain unresolved; no mandatory paid API or CAPTCHA bypass. Do not mark the candidate accepted until actual live results.

## After C002Q — C003

Prepare family UI and engine diagnosis in Git first. Review pinned SearXNG configuration and engine definitions; validate quality categories, black theme, image proxy security, authenticated browser access, independently authenticated AI ingress and rate limits. Reuse existing Caddy; no new reverse proxy container by default. Need operator-selected family DNS name and existing Caddy source/address or approved ingress design before publishing any backend port. Keep loopback-only C002 until authenticated restricted ingress and rollback are ready. Stage local changes and tests in Git, with a single revision-pinned operator command and sanitized receipt; independent read-only Sentinel verification using existing session while valid. Do not request broad agent sudo. Do not publish private topology, credentials, query contents or operational logs.

## Pending

- Host-level PVE headroom, physical link, backup and power reliability remain operator-owned.
- C003 through C010 live acceptance unexecuted.
- C004 private transit addressing, VLAN/bridge, upstream ACL and Tor tests.
- Browser/filter, reverse image providers, quick lookup, Open WebUI attachment contract and license.

## Resume instructions

Read README.md, AGENTS.md, architecture, tool contracts, roadmap, research, C001 and C002 acceptance. Continue C003 sequentially; do not redo C002 unnecessarily. Preserve inference and memory services. Update checkpoint with each accepted milestone. Record actual test evidence, residual limitations and rollback.
