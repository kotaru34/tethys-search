# C004 — IPv4-only candidate tested in CI; live private transit apply pending

Date: 2026-12-06. C000–C002 accepted. Wikimedia and native DuckDuckGo operator gates passed. C002U promoted official upstream maintenance release. Google unresolved, explicitly deferred by operator on 2026-12-06; C003 authorized. VM, family HTTPS edge, direct AI positive and unauthorized workstation TCP denial gates passed per operator evidence; cross-port source isolation and category review remain open. Operator explicitly selected IPv4-only C004 and authorized the full implementation batch.

## Active baseline

- Debian 13.8 guest, 4 vCPU, 6 GiB allocation, 24 GB disk; standard VirtIO NIC; Docker Engine 29.10.1 and Compose 5.8.1.
- SearXNG 2026.12.6-8db8dcca1, source revision 8db8dcca1d56edcc537a5094384b6d32fa264ae4. Canonical Compose image ghcr.io/searxng/searxng@sha256:14f88ab9eea04b0ac5466d9b55bb6d8bb0cc513b016e24cc126fc095636ed583.
- Operator applied C002U at 37a634c34445261c148fb44c57868966dd2da5a7 on 2026-12-06 11:57:42 UTC. New canonical Git pin records that existing live state; no extra deployment required. Operator subsequently fast-forwarded live checkout to the approved C002G revision a364057dc6a93512390afbcab4970cbe13d19efc; documentation-only commits do not require a rollout.
- Native Wikimedia contact URL and list/infobox settings; Wikidata timeout 8 seconds; current settings template deploy/searxng/settings.wikidata.yml.example. Local secret and configuration unchanged by rollout.
- Core 127.0.0.1:8080, 1536 MiB memory limit, persistent cache, no Valkey. Dedicated C003 nginx TLS ingress and scoped nftables active per operator receipt; core remains loopback-only. Family Caddy endpoint operational; no private routing, inference or memory changes yet.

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

## C003 — implementation and historical attempts

Google remains in backlog; do not retry rejected native access at same baseline. The operator approved moving on. C003 candidate removes the nine Google engine names from the exact pinned upstream settings, preserves the existing image/cache/secret and loopback core. [C003 runbook](docs/c003-ingress.md) describes the one-shot VM transaction, dedicated TLS nginx admission layer, Caddy double authentication/CA validation, separate family/AI limits, scoped nftables, edge preflight, rollback and sanitized receipt. No new Caddy or Valkey. Revised per operator topology: one family DNS name through existing Caddy, direct internal IPv4 HTTPS for AI. Distinct per-port source ACLs; certificate includes VM IPv4 SAN. Only family hashes are transferred to Caddy; AI receives the CA certificate and its own credential via protected delivery. Actual Caddy/AI TCP source addresses, VM bind and family DNS/TLS policy are operator inputs; no private topology in Git.

CI fixture at 24d580e599639580a2936e007cdf55ea3accf6ab: 67/67 offline tests and real nginx TLS/role/auth/source/credential/rate tests on a mock core passed ([run 47650096774](https://github.com/kotaru34/tethys-search/actions/runs/47650096774)). After the edge-to-VM TLS preflight addition, both CI workflows also completed successfully at f4112fc4a807e2da7f65cf3fcee16934ad5df07e ([fixture run 47650304339](https://github.com/kotaru34/tethys-search/actions/runs/47650304339)). The preflight itself requires the real Caddy CT and was not live-executed. Run the exact reviewed revision and full suite before applying. No VM/Caddy/nftables production tests executed by agent. C003 still open until operator VM gate, actual edge reload, external source denial, browser/TLS and category review. Native image proxy remains blocked until egress SSRF gate; domain priority lists not selected; no private/Tor claim.

Revised direct-IP code at 6b67c5c8d4969f3e25a267df470a4ff966f2a489 passed both the [offline regression suite](https://github.com/kotaru34/tethys-search/actions/runs/47665646443) and [nginx fixture](https://github.com/kotaru34/tethys-search/actions/runs/47665646611), including direct-IP TLS and cross-source denial with local simulated addresses. Actual Caddy and AI host connectivity not tested.

Operator first VM apply at 41a5b116f9ed34c6df31bce7d47b3eb41c7bd48f: 67/67 offline tests; controls Bing 10/311 ms, DDG 10/643 ms, Brave 6/1054 ms; Wikipedia, GitHub, arXiv, Bing Images, Bing News and Hacker News returned correctly attributed results. Arch Linux Wiki, Bing Videos and PyPI returned zero results without engine errors; these are inconclusive category probes, not confirmed engine outages. Local ingress acceptance failed with ConnectionRefusedError, core_restored=true. No successful VM/edge acceptance claimed. The restored baseline means the candidate Google removal is not active. The original runner had no listener readiness barrier after systemd Type=simple start; a race is plausible, not proven. The guarded retry reuses and checks retained configuration, credentials and CA, archives the failed receipt, waits for both loopback TCP listeners, then repeats the acceptance gates. On failure it emits classified systemd diagnostics and rolls core back again.

Recovery code and three new unit tests passed both CI workflows at 13329f4f3cdda5aaad53835dbb43d43dc3ee9235 ([offline](https://github.com/kotaru34/tethys-search/actions/runs/47666079686), [nginx fixture](https://github.com/kotaru34/tethys-search/actions/runs/47666079757)); actual recovery on VM remains untested.

Second operator attempt at 5f45c5e863ed6f712a9cbf614bdcd81542f1d4fa: 70/70 offline tests, 3/3 accepted controls, same 6/9 category probes passed; core restored again after local acceptance rejected the cross-role family status. systemd active/running, zero restarts. Actual HTTP status was omitted by the old gate, so no successful unauthorized login is proven. Source review found C002 bootstrap sets /etc/tethys-search to 0700, while nginx worker www-data must traverse it to read the htpasswd files. This is a concrete permissions flaw and likely explains HTTP 500 rather than 401; verify on VM. Fix: root-owned originals remain in protected state, systemd stages only bcrypt hashes in its /run runtime directory (0640 root:www-data), checks readability as www-data, and cleans runtime state on stop. No permissions changed on private core directory, no password or TLS key exported to workers. Recovery verifies legacy retained config/receipt, archives attempt and updates managed unit/nginx config; HTTP gates now report actual status. CI tests reproduce traversal denial and runtime file access; both workflows passed at 4a0edd545a2b02f41daa4e04f535069793ea6c63 (73 offline tests and [nginx fixture](https://github.com/kotaru34/tethys-search/actions/runs/47666623303)); live result subsequently passed as recorded below.

## C003 VM acceptance — 2026-12-06

Operator receipt at 1acb787cfb11ac8b511f9a1824ae82b2192ec932, completed 15:39:43 UTC, status vm_ready_edge_pending. All 73 offline tests passed, zero failures/errors/skips. Local TLS ingress accepted two family accounts and one AI account; anonymous and cross-role denied, preferences HTML available, image proxy blocked, AI JSON returned 10 Bing results, HTTP 429 observed. Core image pin and secret preserved; candidate Google engine removal is now active. This is operator evidence, not independent Sentinel or remote-host verification.

| Engine | Results | ms |
| --- | ---: | ---: |
| Bing | 10 | 336 |
| DuckDuckGo | 10 | 690 |
| Brave | 6 | 1007 |
| Wikipedia | 1 | 179 |
| GitHub | 30 | 1077 |
| arXiv | 10 | 98 |
| Bing Images | 34 | 546 |
| Bing News | 10 | 319 |
| Hacker News | 30 | 549 |
| Arch Linux Wiki | 0 | 395 |
| Bing Videos | 0 | 345 |
| PyPI | 0 | 329 |

No engine errors, foreign provenance or unresponsive engines in this run. Last three probes did not pass; repeated empty results warrant category-specific diagnosis, not a claim of provider outage.

Operator subsequently reported successful Caddy deployment and a working family HTTPS endpoint on 2026-12-06. The subsequent operator verify-edge receipt at applied revision 1acb787cfb11ac8b511f9a1824ae82b2192ec932 reports status edge_checked: two family accounts accepted, anonymous and cross-role denied, preferences HTML available, image proxy blocked. Local VM ingress evidence remains intact. Category/control timings and completed_utc are retained VM-stage values, not fresh edge probes. Subsequent operator test from the approved AI host used curl with the transferred public CA, verified HTTPS without insecure mode, authenticated as yuki, and returned 10 JSON results from the selected Bing query (5520 response bytes). This is a successful direct client test, not yet Yuki MCP integration. Operator workstation Test-NetConnection subsequently reported TcpTestSucceeded=False for all three ports (8080, 18443, 18444). This confirms end-to-end denial from that workstation, not the specific enforcing firewall layer or cross-port denial between the two allowed sources. No independent Sentinel test supplied. Next: do not rerun VM apply/retry or edge apply, or advance the VM checkout merely for this documentation commit (verify-edge requires exact applied revision). Remaining checks: cross-port source isolation between the approved hosts, family browser usability beyond basic HTML, and category quality. Transfer files through the operator workstation via authenticated SSH/SCP, not server-to-server SSH; preserve existing firewall boundaries. No secrets in output. C003 not fully accepted yet.

Historical C002U apply is retired once canonicalized; verify its receipt at the applied revision using scoped read-only Sentinel or operator output. Do not rerun earlier bootstrap/migrations. Previous image retained in compose.rollback-c002.yml for explicit rollback only. See deployment runbook. Do not use old settings template against current service.

## C004 — IPv4-only private/Tor candidate

Operator instructed that IPv6 is unsupported and must fail explicitly. No IPv6 route support, no global host/router changes. Existing standard C003 service is preserved. [Runbook](docs/c004-ipv4-profiles.md): dedicated unmanaged second NIC, existing private transit/VPS tunnel, two Docker network-none workers from the already installed pinned SearXNG image, separate root-only state and tmpfs caches, scoped nftables, host-only root access, Tor SOCKS via private transit. No private/Tor endpoint published to Caddy or AI yet. No direct server-to-server SSH, file transfer through operator workstation only.

Candidate code revision 1ebd13f86df07df1ba294fb5fdf66fc3ae625002 passed both [offline suite](https://github.com/kotaru34/tethys-search/actions/runs/47674441890) and [C004 synthetic integration](https://github.com/kotaru34/tethys-search/actions/runs/47674441933): 82 tests, zero failures/errors/skips; real Docker network-none, namespace/nftables, synthetic TCP/DNS/NAT packet capture, root-only local admission, private local destination deny, Tor direct deny/SOCKS TCP only, route loss, Tor config parser and cleanup. Earlier CI found and fixed an nft protocol expression, packet capture flush timing, and asynchronous veth removal race. Synthetic fixture uses a local static BusyBox image, fake DNS/HTTP/SOCKS transport, not real Tor or provider traffic. No live guest or router changes by agent.

Next operator action: attach/identify dedicated unmanaged/down second NIC on the existing private transit in PVE, confirm external router policy is fail-closed, then fast-forward to reviewed C004 revision and run sudo python3 scripts/c004.py apply. Actual NIC, static IPv4/prefix, gateway, public DNS, expected VPS exit IPv4 and private path MTU are interactive inputs, never Git data. Operator-provided diagnostics confirm an available unconfigured second NIC, subnet-wide PBR with a dedicated routing table, an active tunnel default and a normal-WAN reject rule. No private addresses or live configuration are committed. Address reservation and strict upstream failure behavior still need confirmation. New candidate propagates the operator-selected MTU (default 1400) to veth links and the uplink route, verifies the NIC can carry it, checks candidate IPv4 via DAD before assignment and requires gateway ARP reachability. It retains the original physical NIC MTU. No router changes performed. MTU/DAD revision f7e33fd0a0b1e7c5bbc0086fbdf93732f5cffa7a passed [offline suite](https://github.com/kotaru34/tethys-search/actions/runs/47678097436) and [synthetic namespace integration](https://github.com/kotaru34/tethys-search/actions/runs/47678097449), 83 tests, no failures/errors/skips; fixture verified 1400 path MTU, DAD success for unused address and rejection of an occupied address, and retained previous gates. Live private apply remains pending. Runner refuses invalid state, same standard/expected exit, absent router confirmation, resource or C003 receipt mismatch; local gates and rollback in the same transaction. Expected success status local_ready_external_router_test_pending, not full privacy acceptance. Upstream tunnel-loss proof, reboot/Docker restart, actual provider/onion coverage, arbitrary-URL/Chromium SSRF and future authenticated gateway binding remain unverified. No user payloads before these relevant gates.

## Remaining stages

C003 family UI: VM and formal Caddy edge gates passed per operator receipt; direct remote AI positive and unauthorized workstation TCP denial passed; cross-port source ACL, extended browser and category review pending; no AI DNS. C004 IPv4-only local candidate tested in synthetic CI; live apply and external router loss proof pending; C005 fetch; C006 reverse image; C007 lookup; C008 Yuki; C009 acceptance; C010 handoff. No broad agent sudo. Host-level PVE headroom, backup and power checks remain operator-owned. License pending.

## History

[Previous checkpoint through C002U candidate preparation](docs/history/checkpoint-before-c002u.md). Read AGENTS.md, README, architecture, tool contracts, roadmap and relevant acceptance before continuing. Use Git-first one-command workflow and record actual evidence.
