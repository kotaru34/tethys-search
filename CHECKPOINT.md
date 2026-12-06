# C002Q — standard search quality: Google remains open

Date: 2026-12-06. C000–C002 accepted. Wikimedia and native DuckDuckGo operator gates passed. C002U promoted official upstream maintenance release. C002Q still open for Google; C003 family ingress remains gated.

## Active baseline

- Debian 13.8 guest, 4 vCPU, 6 GiB allocation, 24 GB disk; standard VirtIO NIC; Docker Engine 29.10.1 and Compose 5.8.1.
- SearXNG 2026.12.6-8db8dcca1, source revision 8db8dcca1d56edcc537a5094384b6d32fa264ae4. Canonical Compose image ghcr.io/searxng/searxng@sha256:14f88ab9eea04b0ac5466d9b55bb6d8bb0cc513b016e24cc126fc095636ed583.
- Operator applied C002U at 37a634c34445261c148fb44c57868966dd2da5a7 on 2026-12-06 11:57:42 UTC. New canonical Git pin records that existing live state; no extra deployment required. Operator subsequently fast-forwarded live checkout to the approved C002G revision a364057dc6a93512390afbcab4970cbe13d19efc; documentation-only commits do not require a rollout.
- Native Wikimedia contact URL and list/infobox settings; Wikidata timeout 8 seconds; current settings template deploy/searxng/settings.wikidata.yml.example. Local secret and configuration unchanged by rollout.
- Core 127.0.0.1:8080, 1536 MiB memory limit, persistent cache, no Valkey. No ingress, routing, proxy, inference or memory changes.

## Accepted operator evidence

[C001](docs/acceptance/C001.md), [C002](docs/acceptance/C002.md), [Wikimedia](docs/acceptance/C002W2-C002WD.md), [C002U](docs/acceptance/C002U.md). 52 offline tests passed; canary and production confirmed native DDG. Production tests: Bing 10 results/220 ms, Brave 6/898 ms, DDG 10/698 ms, Wikipedia EN/DE 133/111 ms, Wikidata sourced infobox/2820 ms; zero engine errors or foreign provenance in tested queries. Independent post-upgrade Sentinel verification pending. Yahoo and Mwmbl had passed earlier image but not retested at this stage. No aggregate load or latency guarantee.

## C002G — completed, Google unresolved (operator evidence)

Operator ran the approved revision a364057dc6a93512390afbcab4970cbe13d19efc on 2026-12-06; receipt completed 12:21:44 UTC. Status: google_unresolved. All 58 offline tests passed, zero failures/errors/skips. Production unchanged according to runner identity/config fingerprint gate. Image remains the canonical C002U digest above. Evidence supplied by operator; independent Sentinel verification not performed.

| Engine | Results | Elapsed ms | Status |
| --- | ---: | ---: | --- |
| Bing | 10 | 333 | ok |
| DuckDuckGo | 10 | 630 | ok |
| Brave | 6 | 941 | ok |
| Google | 0 | 544 | forbidden, unresponsive |

All four probes used English; zero foreign results/errors. Native Google source blob afa863a4f9a7e5ae680a0e76e39df228a24d1a56 verified. Second Google query not run after first failed. DDGS Google disabled; Whoogle retired; Googler, googlesearch-python and OpenSERP evaluated separately in parser CI, not as live VM fixes. Startpage, Ecosia, CSE and partner access not live-tested. See [Google recovery matrix](docs/google-ten-route-audit.md). The ten-route investigation is not ten live fixes.

## Next decision — C002Q remains open

Preserve accepted production image/config; no repeat of the rejected native query at the same baseline. Review a genuinely applicable upstream fix or supported provider access before another targeted Google test. Alternatively, operator may explicitly defer Google and authorize C003 with the accepted providers; current C003 gate is not changed by this evidence update. No inferred IP-block diagnosis, provider substitution, or aggregate latency guarantee.

Historical C002U apply is retired once canonicalized; verify its receipt at the applied revision using scoped read-only Sentinel or operator output. Do not rerun earlier bootstrap/migrations. Previous image retained in compose.rollback-c002.yml for explicit rollback only. See deployment runbook. Do not use old settings template against current service.

## Remaining stages

C003 family UI: authenticated restricted existing Caddy ingress and separately authorized AI ingress; operator-selected DNS and Caddy source/address required before exposing backend. C004 fail-closed routing; C005 fetch; C006 reverse image; C007 lookup; C008 Yuki; C009 acceptance; C010 handoff. No broad agent sudo. Host-level PVE headroom, backup and power checks remain operator-owned. License pending.

## History

[Previous checkpoint through C002U candidate preparation](docs/history/checkpoint-before-c002u.md). Read AGENTS.md, README, architecture, tool contracts, roadmap and relevant acceptance before continuing. Use Git-first one-command workflow and record actual evidence.
