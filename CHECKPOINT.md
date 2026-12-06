# C002 — standard SearXNG accepted

Date: 2026-12-06. C000–C002 accepted. C002W2 and C002WD Wikimedia operator tests passed; C002A operator audit passed; matching IPv4 egress confirmed; C002U official upstream maintenance rollout candidate prepared. C003 waits for real Google, DuckDuckGo and Wikipedia acceptance, not their removal. Evidence: [C001](docs/acceptance/C001.md), [C002](docs/acceptance/C002.md).

## Current baseline

Debian 13.8 guest, 4 vCPU, 6 GiB allocation, 24 GB disk, standard VirtIO NIC; Docker Engine 29.10.1 and Compose 5.8.1. Project checkout /opt/tethys-search. Standard SearXNG image 2026.12.4-e734a72f5 pinned to amd64 digest aec94a68730c42e7c9466490de4ebeb32c1285fda5047dcb50db8e8686d39eb5. Loopback-only 127.0.0.1:8080, 1536 MiB container limit, local secret/config outside Git, no Valkey. Operator apply at a26ee86f01f8a837c96d5b929e0949366ca4d237 passed all gates. Root-owned receipt and independent Sentinel verify passed; no new agent sudo. Live guest checkout advanced to 9b2c24a174aed10ab37ef1f3e354684de9b030e7; native Wikimedia contact correction and Wikidata-specific 8s timeout active. No Caddy, PVE, router, inference or memory changes.

## Known limitations

- Bing and Brave returned 10 and 23 results; Google, DuckDuckGo and Wikipedia returned no results in initial individual probes. Follow-up Google forbidden, DDG CAPTCHA, Wikipedia no matching results and no corresponding error class in returned API metadata. Do not bypass CAPTCHA or access controls. Diagnose Wikipedia and provider availability at C003.
- 13 lines of the last 100 container log lines matched error/traceback heuristics; exact causes not yet independently inspected.
- General search succeeded before/after restart and recreate and via independent probe; 302–888 ms measured, not load or throughput benchmark. Core snapshot 120 MiB. Guest available RAM 5189 MiB, disk free 18510 MiB, no swap in use.
- C002 local address/listener tests do not establish remote isolation. C003 access policy and C004 fail-closed routing not yet implemented.

## Next action — C002W2

C002W receipt: all offline tests passed; MediaWiki migration failed with RuntimeError and rollback restored baseline; Chromium installed and ordinary headless Google challenge / DDG no recognized results. Exact cause of failed migration is not known because the previous script omitted failure substage. Inspected exact upstream e734a72f5 source: native Wikipedia and Wikidata require general.contact_url in setup, otherwise are not registered. Stock setting is false. Use approved revision-pinned scripts/wikimedia_native.py apply to set public repository issue URL as contact and retain native list+infobox output; no other provider changes. The runner executes all offline tests (34 expected), records bounded redacted startup diagnostics and exact failing stage, verifies native Wikipedia English/German with provenance, checks general health, records separate Wikidata results and rolls back on migration failure. Then independently verify without sudo. See [native Wikimedia repair](docs/wikimedia-native.md). Do not apply earlier C002Q/C002W commands. Google/DDG unresolved, no promise of provider availability; C002Q remains open and C003 waits. No new package, browser or proxy in this step. Candidate not yet applied or tested live.


## C002W2 follow-up: individual query isolation

Operator receipt from e6c44171cbbddf9782573cab713e4e3a7e967ecd: native Wikipedia and Wikidata loaded; Wikipedia English probe yielded one genuine result and one infobox but two unresponsive engines; rollback restored baseline. Offline tests passed. Baseline logs confirmed missing Wikimedia contact markers. Pinned upstream webadapter.py parse_generic explicitly adds category engines to the explicit engines list, so the former request sent both Wikipedia and default general engines. Individual probes now omit categories and separately count foreign result/error provenance. The actual engine names of the two prior errors were not retained, so their identities are unverified. Corrected both Wikimedia and generic quality query builders. Added three regression tests (37 total expected). New tests and isolated live queries not yet executed. Reapply scripts/wikimedia_native.py apply at the new approved revision; independent verify remains required. No Google/DDG repair claimed. C002Q remains open.

Source: https://github.com/searxng/searxng/blob/e734a72f5/searx/webadapter.py


## 2026-12-06 — offline fixture correction

Operator receipt at f2fc798ca23a5762b7d890bd64cd24239e2dfb04 reports failed offline tests and rollback not_modified; no runtime configuration was changed. Static inspection identified an old mixed-provider fixture expecting status ok despite the newly strict foreign-provider rejection. Corrected its expectation to failed and added a separate isolated valid+spoof-host fixture. No weakening of engine isolation. The exact failing test name was not retained in the old receipt. Added scripts/offline_check.py, returning structured counts and bounded failing test IDs; migration now records its summary even if the gate fails. GitHub Actions offline workflow added (read-only permissions, pinned checkout), expected suite 38 tests. No live acceptance claimed. Reapply wikimedia_native.py only at the approved revision. Google/DDG remain unresolved and C002Q remains open.

## C002W2 success and next action — C002WD

Operator receipt at 2026-12-06T10:45:38Z, revision a187e5a8cde10096d33714c0b414b4ee32e151e5: 38 offline tests passed; Wikipedia EN 672 ms, DE 147 ms, each one article and infobox, zero unresponsive/foreign errors or results. Native settings digest e673b0fec20b2ad170ea5fdc1d04dbcc56ede16b01ab8875cddebe79f0bbd904, configuration retained. Wikidata loaded but returned zero results and one unresponsive error after 3003 ms. General search 20 results, two unresponsive after 3004 ms. This is operator evidence, not independent Sentinel verification in this turn. Wikipedia live operator acceptance passed; preserve this baseline. Google/DDG remain unaccepted.

Pinned upstream settings give Wikidata a 3.0-second timeout; its native adapter uses a SPARQL POST. The near-exact 3s failure suggests a timeout, but the prior receipt did not record its error category. Prepare C002WD with only Wikidata timeout raised to 8.0 seconds; other engine settings unchanged, no global timeout increase. This may raise worst-case general search latency while Wikidata is selected. Run approved revision-pinned scripts/wikidata_timeout.py apply after GitHub CI passes. It records classified engine errors, verifies isolated Wikidata with genuine provenance and Wikimedia entity URL (including infobox), tests Wikipedia EN/DE regression, and rolls back only to the already working Wikimedia configuration on failure. No new packages, public ports, route changes, or targeted Google/DDG probes. Independent verify available without sudo. Four new tests (42 total expected). Live Wikidata acceptance and general performance tuning remain pending.

Sources: https://github.com/searxng/searxng/blob/e734a72f5/searx/settings.yml and https://github.com/searxng/searxng/blob/e734a72f5/searx/engines/wikidata.py

## C002WD success and C002A next action

C002WD operator receipt confirms genuine Wikidata infobox at 5989 ms, Wikipedia English 119 ms and German 223 ms, zero errors/foreign results, 42 offline tests passed. Settings retained. [Wikimedia evidence](docs/acceptance/C002W2-C002WD.md). Independent verification still pending. Do not rerun previous bootstrap or replace the known working config.

Google/DDG source-level diagnosis and recovery decision tree: [Google/DDG recovery](docs/google-ddg-recovery.md). Run approved pinned scripts/provider_error_audit.py after CI PASS. It validates existing C002WD receipt and live settings digest, collects local engine inventory, classified /stats/errors contexts and bounded existing Docker log evidence, then checks unchanged core. No upstream search queries, restarts, package installs or config changes; writes sanitized C002A receipt. Three new unit tests (45 total expected). Evidence may be missing after restarts; absent records are not success. Actual Google/DDG live acceptance remains open. Do not bypass origin controls or misattribute results.

## C002A result — access recovery decision gate

Operator audit passed: 45/45 offline tests, working Wikimedia settings verified, zero new upstream searches. Google HTTP 403 (two log observations), native DDG CAPTCHA (nine log lines), DDG Web HTTP 202 and missing bootstrap link. No retained error metrics contexts. Compared current upstream engine files: Google and DDG Web identical, DDG HTML changed header construction but no verified repair. See [recovery plan and live audit evidence](docs/google-ddg-recovery.md). Next: compare actual public egress of guest and ordinary laptop browser, verify provider-supported access in the ordinary browser, and only then bounded isolated revalidation if access restored. No speculative container upgrade or more repeated failing requests. Neither provider is accepted, and C003 remains gated. Documentation only; no new deployment command needed yet. Independent verification remains pending.

## Standard IPv4 comparison

Operator confirmed identical public IPv4 from guest curl and laptop browser via the same IP-check endpoint. Address intentionally omitted. No evidence that standard IPv4 routing needs repair. Provider-specific request/session differences remain; exact upstream risk criterion unverified. Next diagnostic lead is the exact previously successful DDGS CLI invocation, version and backend (not auto success alone). See updated recovery plan for supported provider access references. No new deployment command or runtime change. C002Q remains open.

## C002U next action — verified official upstream image

New upstream PR #7027 merged 2026-12-06 10:44 UTC, closes DDG #6986/#6779 by correcting language-header handling. Upstream integration passed; exact official linux/amd64 image independently resolved and pinned to sha256:14f88ab9eea04b0ac5466d9b55bb6d8bb0cc513b016e24cc126fc095636ed583 (source 8db8dcca1d56edcc537a5094384b6d32fa264ae4). DDGS 9.16.1 explicitly disabled Google upstream, confirmed commit 92ab081. No proven Google recovery. Use scripts/upstream_candidate.py apply after CI passes. Test disposable canary on same standard network, separate secret/cache, loopback random port, verify Wikimedia/Bing/Brave and isolated DDG (second only after first succeeds), then conditionally promote exact image with regression checks and rollback. No new Google request, no alternate exit or challenge automation. Production original compose remains canonical until successful operator receipt is reviewed and Git pin canonicalized. [Details](docs/upstream-maintenance-20261206.md). Seven new offline tests expected, 52 total. No live rollout executed yet. C002Q remains open and C003 gated.

## After C002Q — C003

Prepare family UI and engine diagnosis in Git first. Review pinned SearXNG configuration and engine definitions; validate quality categories, black theme, image proxy security, authenticated browser access, independently authenticated AI ingress and rate limits. Reuse existing Caddy; no new reverse proxy container by default. Need operator-selected family DNS name and existing Caddy source/address or approved ingress design before publishing any backend port. Keep loopback-only C002 until authenticated restricted ingress and rollback are ready. Stage local changes and tests in Git, with a single revision-pinned operator command and sanitized receipt; independent read-only Sentinel verification using existing session while valid. Do not request broad agent sudo. Do not publish private topology, credentials, query contents or operational logs.

## Pending

- Host-level PVE headroom, physical link, backup and power reliability remain operator-owned.
- C003 through C010 live acceptance unexecuted.
- C004 private transit addressing, VLAN/bridge, upstream ACL and Tor tests.
- Browser/filter, reverse image providers, quick lookup, Open WebUI attachment contract and license.

## Resume instructions

Read README.md, AGENTS.md, architecture, tool contracts, roadmap, research, C001 and C002 acceptance. Continue C003 sequentially; do not redo C002 unnecessarily. Preserve inference and memory services. Update checkpoint with each accepted milestone. Record actual test evidence, residual limitations and rollback.
