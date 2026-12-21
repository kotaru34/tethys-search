# C011 — Community source-pin synchronization candidate (2026-12-21)

Operator reported ordinary group users no longer receive Tethys Search after native 0.9.2 update, although read grants and model binding remain. Community 70ef953 policy explicitly checks the exact stored tool SHA-256 for non-admin retrieval and invocation; admin bypasses it. Likely stale environment pin; host mismatch not yet observed. Candidate verifies actual source against the reviewed generated 0.9.2 AST, preserves all container environment except that pin, immutable image, host configuration, persistent mounts and access grants. Manual bridge Docker only; preflights a stopped replacement before stopping old, checks runtime policy and health, rolls back on failure. Existing updater requires --sync-community on detected local Community deployment. No Search VM/quotas/model/ACL changes. Local 38 mock/native tests pass. First real Docker CI 50711072956 and diagnostic 50711161529 refused unset versus false OomKillDisable; candidate normalizes only that semantically identical default, with explicit true still rejected. Exact revised candidate 25670f011b2d73f39a10e059ade684ffc2f6ff01 CI green: native 50711299005 (39 tests including real Docker create/start with exact image, bind and named mounts, fixed published port), offline 50711298996. 2026-12-21 operator receipt: community_native_pin_synced, access_grants_preserved=true, community_policy_accepts=true, image_mounts_config_preserved=true. Core pin rotation accepted; ordinary-user live chat subsequently confirmed working by operator (2026-12-21). Community access restoration accepted. Temporary clone cleanup encountered root-owned Python bytecode after success; use sudo python3 -B for future operator commands. Live Core test pending. See [Community pin runbook](docs/community-native-pin.md).

# C011 — native image-history candidate (2026-12-20)

Operator reported a prior-message reverse-image request failing with attachment_required. Confirmed latest-turn-only selection in native adapter. Candidate 0.9.2 anchors saved-chat retrieval to the owner-filtered active user_message_id ancestor chain, exposes compact 1-based newest-first choices, emits accurate validation statuses, preserves PDF behavior and the existing seven tool functions. Search production remains 65e09af890c1b8d551c9a2a2511db54418fb7c90 with no quota changes. Local generated-artifact tests and API update fixtures passed (19 native + 9 simple + 3 updater). Exact candidate 30a8307d63676e385ac4b452c066eca4fb2ff6eb CI green: C011 native 50601844425, offline regression 50601844540. Generated 0.9.2 artifact 17355304176. Core registry activation and old-chat live test remain pending. See [native image history](docs/native-image-history.md).

# Trusted AI search quota removal — production accepted (2026-12-17)

Operator receipt: `C008AIRate`, status `ai_rate_quotas_removed`, revision `65e09af890c1b8d551c9a2a2511db54418fb7c90`. All 6 checks true: accepted_baseline, ai_tls_no_time_quota, family_anonymous_denied, family_cross_origin_denied, native_proxy_paths_denied, runtime_invariants_preserved. Both exact-pin CI runs passed (49944994645, 49944994660). This is the new confirmed Search production pin; this documentation-only commit is NOT a new runtime revision. Independent Sentinel verification has not been performed. C012 remains deferred. Native 0.9.0 is compatible; 0.9.1 artifact 17066012802 is built and CI-tested, but registry update and real chat use of 0.9.1 are not yet confirmed. Next: optionally update the existing same-ID tool, then observe ordinary Yuki search behavior without artificial quotas. No provider or router changes. See [AI rate policy](docs/ai-search-rate-policy.md).

# C004 — actual chat onion-search empty-result diagnostic

2026-12-12 actual Yuki chat observation: direct v3 Ahmia homepage fetch HTTP 200 through Tor, but two onion searches reportedly returned empty. Native output on one search had zero normalized candidates and no engine errors, not proof of an empty origin index. Old v2 address rejection is expected. Pinned SearXNG Ahmia adapter (8db8dcca1d56edcc537a5094384b6d32fa264ae4, searx/engines/ahmia.py) selects exact li class=result, extracts redirect_url and caches rolling form token for 60 minutes; upstream Ahmia template/view at 7d52a56394ab6140651420364f76561e210ff251 still uses these selectors and a rotating six-hex-field/value token, redirects invalid token to homepage, and has an explicit noResults marker. Thus an empty native response could be upstream no hits, token/markup issue, or local normalization (which drops invalid URLs and empty titles before candidate_count). No confirmed cause. New operator-only diagnostic compares raw native row counts with the existing normalizer and final ranking on the same bytes; two benign public control terms, one conditional direct ordinary fresh-token request over the existing Tor namespace if native output has unexplained emptiness. Stops on provider failure/refusal, reports only counts/status, never exports token, URL, title or query. Search runtime stays 5320c38d; exact release CI and live diagnostic pending.

## Prior checkpoint

# C006 — live profile visual and attachment acceptance complete; native chat review

2026-12-12 C006ProfileVisualFollowup, candidate 49f99f324ea965e9e93dd51e6dedda720b64be47, installed 5320c38dd47a165ac7983edc4df896b115580883: status profile_visual_attachment_ready; all three required checks true. Both profiles acquired the alternate public Flickr fixture (HTTP 200, 288064 bytes each) and completed actual image attachment add, one-use grant, Yandex execution and removal. Private 16345 ms, Tor 22101 ms; both partial, provider HTTP 200, 3 matches and 3 source references each, content/provenance observed. Prior IQDB successes in both profiles and Private trace.moe success stand; Tor trace.moe HTTP 403 remains an external provider limitation, cause not established, no equivalent retry planned. The original Wikimedia URL acquisition failure is separate. Partial visual results do not prove exact identity or result relevance. Exact follow-up CI 48926933490 passed. Production Search remains 5320c38d; native 0.8.0 artifact 16596101202 from release CI 48926000559. Current registered 0.8.0 chat use not yet observed. No additional Search migration needed for this acceptance.

## Next

Use native 0.8.0 in the existing Open WebUI tool and observe ordinary real chat use. Provider-specific refusals remain visible to the caller. Return to C009/C010 product handoff: current-pin ledger, actual family browser and native chat observations, recovery limitations. PDF remains a local operation outside profile parity. Do not repeat earlier synthetic tests or registry formatting diagnostics solely for signoff.

## Prior checkpoint

# C006 — live reverse-image profile activation accepted; Yandex attachment review

2026-12-12 live C006ProfileVisual 5320c38d: 15/15 required checks true, profile_visual_ready_provider_review. Private IQDB 3 results/18018 ms; Tor IQDB 3/26073 ms; Private trace.moe 3/13284 ms; Tor trace.moe provider HTTP 403/19516 ms. Both Yandex trials stopped at Wikimedia image acquisition, not provider upload (7681/8403 ms). Both attachment lifecycle checks and profile isolation passed. Production Search 5320c38d; native 0.8.0 artifact 16596101202 from exact CI 48926000559 success; actual Core import not yet confirmed. Follow-up operator-only attachment trial uses the original Flickr URL for the same licensed Nalgene photo (Olgierd, CC BY 2.0; https://commons.wikimedia.org/wiki/File:Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg). Acquire within each selected namespace, then actual attachment add/grant/Yandex execute/remove via local Private and TLS Tor. One upload per profile only if acquisition succeeds; no repeat of trace.moe refusal. No installed revision or configuration changes. Native source remains 0.8.0.

## Prior checkpoint

# C006 — profile visual activation candidate

C006 0.8.0 activation candidate: revision-only migration from accepted C007 8f3f788, retains C004 settings, C005 pin, seal and ingress, extends root-owned admission to visual_profiles. Runs six fixed public URL visual trials (three already admitted providers, each profile once) through local Private and real TLS Tor; validates profile/provenance and requires actual provider response evidence per profile, reports content separately and rolls back on contract/runtime gate failure. Separate image attachment vault lifecycle checks; actual attached-image upload not yet observed live in these profiles. All six CI layers passed at c19b31f5 before native/activation additions. Exact candidate CI required before apply.

## Prior checkpoint

# C006 — native profile visual candidate

C006 native profile visual candidate 0.8.0: existing remote consent methods receive selected profile for add/grant/remove and URL grants, native and harness forward reverse_image through the existing function, client rejects cross-profile results; image cache already includes profile. PDF behavior unchanged. Current Search production 8f3f788. Migration and live provider acceptance still pending.

## Prior checkpoint

# C006 — profile visual gateway candidate

The scoped transport is now connected to the existing gateway and root operator. Explicit visual_profiles admission binds image attachment/URL grants, model requests and root network work to the selected profile. Current production lacks this admission. Tests cover one-use grants, cross-profile rejection, cleanup and backend result mismatch. Native client and reviewed activation remain next.

## Prior checkpoint

# C006 — scoped visual network worker candidate

Added root-only profile transport using existing C004 namespace and C005 account, with explicit visual admission and pre/post seal checks. Worker checks actual namespace inode before network access. No public activation. Next integrate grants, gateway, native and migration.

## Prior checkpoint

# C006 — visual transport fixture correction

Corrected Lens test to set transport.profile explicitly. Corrected Tor proxy binding to match the fixed C004 benchmark-range transit endpoint rather than RFC1918 assumptions. Exact release gate pending. Existing production remains 8f3f788.

## Prior checkpoint

# C006 — profile visual transport candidate and corrected PDF scope

Operator scope correction: attached PDF parsing/OCR is local computation, not a network-profile capability. Keep existing PDF behavior; remove PDF from Private/Tor parity planning. Retrieval of a remote PDF, if supported in future, belongs to fetch. No new PDF feature requested. Reverse-image parity is the next actual networking task. Initial candidate adapts existing C006 fixed-endpoint POST and raster URL acquisition to a trusted worker profile and Tor SOCKS envelope; preserves Standard protocol compatibility, restricts nonstandard providers to already admitted trace.moe/Yandex/IQDB, and keeps public gateway/root operator Standard-only until scoped lifecycle and integration tests. No live upload or deployment.

## Prior checkpoint

# C007 — live document lookup accepted

2026-12-12 live C007ProfileDocument at 8f3f788: all nine checks true, status profile_document_lookup_ready_native_update_pending. Private 1 fetched document, 3 document excerpts, 15325 ms; Tor 1 fetched document, 3 document excerpts, 17084 ms; both ok, no fetch errors. Exact offline and six-part release CI passed (48923929176,48923929088). Native 0.7.1 artifact 16593424419 ready for existing editor update. Live fetch_top=2 remains unobserved, covered offline. Search production 8f3f788. Next C006 profile reverse-image transport review.

## Prior checkpoint

# C007 — document lookup input hardening

Document-enrichment candidate skips references that cannot be safely canonicalized and rejects empty extractive query terms before issuing a search. Added regressions for both. Exact release gate applies to this revision.

## Prior checkpoint

# C007 — profile document lookup migration candidate

C007 document lookup 0.7.1 candidate: exact accepted C004 9a1c4305 worker receipt/journal reconstruct gateway baseline; verify worker settings, fixed installed runtime, scoped network, C005 pin and existing seal. Revision-only activation and exact rollback; two actual same-profile FreeBSD document lookup probes (local Private / TLS Tor), require real document excerpts and provenance. Core smoke adds document lookup; native registry version metadata follows 0.7.1, no extra registry work requested. Exact release gate pending. Reverse image profile support not yet implemented.

## Prior checkpoint

# C004 — live expanded workers accepted; document lookup candidate

Live 9a1c4305 C004ProfileWorkers accepted: 14/14 checks; 18 Private and 19 Tor engines, all eight additions enabled. Both image pools returned Bing and Commons; both video pools returned SepiaSearch and YouTube; both package pools returned all four indexes. All six queries had content, no engine failures, 4.609–5.428s. Standard/Private/Tor exits matched expected classifications; network preserved, fresh seal accepted. Search production 9a1c4305. Native 0.7.0 already registered. New 0.7.1 candidate adds same-profile document-enriched lookup using existing C005 fetch admission and shared deterministic passage ranking. Up to two documents, bounded time, distinct preview/document provenance and explicit failed fetch counts. Exact CI and migration pending; reverse-image profile transport remains separate.

## Prior checkpoint

# C004 — expanded worker lifecycle candidate

Operator accepted native 0.7.0 formatting: registry 9d06e23 reported valid syntax, same AST, active tool, matching version and stored spec. No further registry work requested. Current Search db0ed9f. Candidate expands both C004 worker settings with the seven previously reviewed video/package engines plus wikicommons.images; image pool Bing + Commons. Wikimedia upstream source uses unauthenticated MediaWiki API; Openverse upstream notes poor availability and is deferred. New operator migration verifies accepted fetch receipt, preserves settings outside both C004 workers, stops/restarts the existing C004 supervisor locally, compares scoped nft/routes/address semantics and runtime hashes, verifies exits and actual /config membership, then rebinds the gateway seal with unchanged C005 pin. Six bounded provider probes are reported independently of provider availability; exact release CI and live worker migration pending. Rollback restores old settings and source with a fresh seal, since worker identities change. No further Core import needed for this server-only package.

## Prior checkpoint

# C009 — registered 0.7.0 version confirmed; source comparison pending

Operator follow-up registry receipt: active and stored spec true, version_0_7_0 now true, exact and normalized source still false. The specific difference is unknown. Added optional read-only --diagnose comparison with expected generated source inside Core; bounded output gives hashes, counts, line coordinates, whitespace and AST comparison flags. AST equivalence is diagnostic only; existing exact-source acceptance unchanged. Generated tool source remains the accepted 0.7.0 artifact. Search runtime unchanged.

## Prior checkpoint

# C005 — Core generated 0.7.0 smoke accepted with media review; registry update pending

2026-12-12 Core operator receipt at d3c618a: generated native source SHA-256 92c1ada54f6793cc9d8c528148caa925935bb8cd589a516be89e22c0bebd38d8, actual Open WebUI version verified, 12/13 checks true, owui_client_ready_media_review. Private image 3 hits/4535 ms; Tor image unavailable/4744 ms. Private fetch 2975 chars/8609 ms; Tor fetch 2975 chars/19316 ms; Tor Project onion 1224 chars/9292 ms; Ahmia 3 results/6012 ms; Tor science lookup 3 excerpts/4690 ms. Both wiki searches passed. Registry check found active same-ID tool and stored spec, but source hash, newline-normalized hash and 0.7.0 version did not match. Registered version is not identified by the receipt; no claim that Yuki uses the new source. Next: explicitly update existing tool editor with exact artifact Python source and recheck registry, then live chat. Search runtime remains db0ed9f. Tor image cause not established.

## Prior checkpoint

# C005 — live profile fetch and Ahmia accepted; Core update pending

2026-12-12 operator receipt db0ed9fb082ae6062ceff54c9e0e69f02164a40e: profile_fetch_ready_native_update_pending; all 13 required checks true. Private RFC HTTP 200 / 2975 chars / 8612 ms; Tor RFC HTTP 200 / 2975 chars / 9032 ms; Tor Project v3 onion auto HTTP 200 / 1224 chars / 9748 ms, trafilatura, same origin and marker matched, zero warnings. Independent Debian onion page unavailable / 20090 ms; underlying cause not established. Ahmia returned 3 valid Tor-profile onion results, no engine failures. Actual C005 operator pin 22a2722 and prior worker modules retained. Current production Search db0ed9f; generated native 0.7.0 import and Core registry/chat evidence pending. Core smoke now uses the successful public onion fixture in auto mode and explicitly checks Ahmia provenance. Image provider availability is reported separately from the required retrieval and onion checks. Video/package pools still require C004 lifecycle.

## Prior checkpoint

# C005 — live fetch observed, onion extraction incomplete; revised acceptance

Operator receipt da0587e: Private RFC HTTP 200, 2975 chars / 8651 ms; Tor RFC HTTP 200, 2975 chars / 9312 ms; Tor Project onion root HTTP 200, no_extracted_text / 9831 ms in documentation mode. Automatic rollback restored exact C005 pin, gateway state and seal. Exact prior CI passed (48920273905). Root cause of empty extraction not established. New candidate tests root in auto mode plus official Debian About page; at least one must return real identified content. Ahmia actual results separately reported; no results do not negate verified fetch transport. Production remains 9f3793c until successful migration.

## Prior checkpoint

# C005 — profile fetch migration candidate

55cf184 implemented profile fetch and passed five of six product layers; evidence found a residual Standard-only check. Fixed the contract at the intended entry point and restored the attachment grant check. Added exact C005 pin/receipt and gateway migration from live 9f3793c with preserved runtime seal, rollback, private/Tor RFC and official v3 onion smoke, and a single Ahmia observation. Existing image/onion engines need no C004 restart; video/package settings expansion remains separate. Exact CI required before apply.

## Prior checkpoint

# C005 — profile fetch code candidate

New independent C005 pin 22a2722297d217e359d5c0bf0f396f83f0558fe7 changes only root operator admission, reuses installed runtime modules. Candidate gateway routes explicit Private/Tor fetch through the existing C005 broker with separate root config fetch_profiles and runtime seal checks. Uses existing profile-keyed snapshots. Current production 9f3793c. Coordinated pin/receipt migration, live v3 onion smoke and exact CI remain pending.

## Prior checkpoint

# C004 — live quality/lookup accepted; parity candidate correction

Operator receipt at 9f3793c: profile_lookup_ready_native_update_pending, all 15 checks true; Private wiki 2 excerpts/5308 ms, Tor science 3 excerpts/5060 ms. Bing diagnostic returned 10 candidates, target domain rank 1 before filtering and no survivors; this does not establish topical relevance and needs a better precision/recall diagnostic. Operator observed obsolete onion v2 fetch and missing Ahmia in existing API. Parity candidate fixes explicit onion category guidance and local v2 diagnostics; Tor fetch admission remains pending. Prior CI 48918524428 failed only on absent optional Private using_tor_proxy key in the offline merge test; corrected. Production Search is 9f3793c, native registry update pending verification.

## Prior checkpoint

# C004 — parity candidate CI fixture correction

431a7d6 Private isolated pinned-image boot succeeded with 17 engines and all seven additions enabled. Tor isolated boot exited; pinned network.py confirms using_tor_proxy requires external check.torproject.org verification. Retain the actual production proxy check, use exact upstream merge for Tor offline, and require guest Tor boot evidence later. Shell installer missing shared category module corrected. 0.6.1 at 9f3793c remains green and ready for the prior migration.

## Prior checkpoint

# C004 — expanded profile native candidate 0.7.0 and boot fixture

Native capability catalog now matches the expanded server categories, including image/video/packages and Tor-only onion. Actual pinned-image boot fixture checks both C004-derived settings with seven additional engines in network-none CI. Prior 0.6.1 quality/lookup revision 9f3793c passed exact CI; that remains the next production migration. Candidate 0.7.0 still needs exact CI, C004 settings lifecycle and C005 fetch transition. [Parity review](docs/c004-profile-parity.md).

## Prior checkpoint

# C004 — expanded profile category backend candidate

Prior 0.6.1 quality/lookup migration 9f3793c exact release gate passed. Added shared capability catalog, image/video/packages/onion backend candidate, expanded worker settings renderer and synthetic regressions. [Profile parity](docs/c004-profile-parity.md). Native adapter/CI boot and scoped lifecycle migration remain pending. Production remains 1239113d.

## Prior checkpoint

# C004 — combined profile quality and lookup migration candidate

The 0.6.1 native/lookup candidate is prepared together with a revision-only Search migration preserving the current C004 seal, a single same-response Bing quality observation, exact rollback and extended Core smoke. Current deployed Search remains 1239113d. [Combined migration](docs/c004-profile-lookup.md). C005 fetch requires independent source-pin transition.

## Prior checkpoint

# C004 — profile lookup candidate and requested-profile error fix

Operator observed Tor fetch blocked and science lookup rejected with wrong profile label. Prepared snippet-only private/Tor lookup with same profile search transport, explicit excerpt provenance, native 0.6.1 and gateway/client regressions. C005 fetch admission remains separate. [Lookup review](docs/c004-profile-lookup.md). Bing quality candidate 115dab5 exact release and offline CI passed; no new runtime deployment yet.

## Prior checkpoint

# C004 — real native chat observed; Bing relevance regression

Operator screenshot confirms actual Tor calls, Bing first-word noise, DDG access denied/suspended, repeated calls. Candidate adds bounded Bing-only lexical screen and read-only same-response quality probe; probe excludes previously refused DDG. See [quality review](docs/c004-profile-quality.md). Current deployed pin remains 1239113d; native source registry hash not yet independently checked. No private query or output recorded.

## Prior checkpoint

# C004 — Core profile smoke accepted

2026-12-12: Core generated native 0.6.0 smoke at production 1239113d1042d6a98189c2af3e079bf1203aa882 returned owui_client_ready; all six checks true. Private partial 1 result/4177 ms; Tor ok 2 results/5888 ms. Media unsupported and PDF blocked in both profiles. Open WebUI version verified. Candidate source SHA-256 4851bb4ec936a73a62e5a6f573394a5be4468e6dd884bf911e3d87f9446b536f. Operator receipt; actual Workspace registry update and chat verification pending.

## Prior checkpoint

# C004 — profile gateway live accepted; Core update pending

2026-12-12: operator receipt at 1239113d1042d6a98189c2af3e079bf1203aa882 returned profile_gateway_ready_native_update_pending. All 17 checks true; private local 2 results/10840 ms, Tor authenticated TLS 2 results/6143 ms, Standard search passed, all three exit metadata states as expected, operator OCR complete, seal current. Exact offline and six-layer CI independently verified successful (48914749270, 48914749305). Current Search production is 1239113d. Next: Core profile smoke and native 0.6.0 import/registry/chat acceptance. Actual router fault deferred as documented.

## Prior checkpoint

# C004 — migration and Core profile smoke candidate

The profile migration and 0.6.0 registry checks are prepared. Added a dedicated fixed-public-query Core container smoke (`c006_c007_owui_product_check.py --profiles`) and stricter result provenance, plus TLS consent denial and service checks in migration. Exact release gate required before live apply. [Migration](docs/c004-profile-migration.md).

## Prior checkpoint

# C004 — profile migration candidate and CI corrections

09d23f8 product CI 48914235259: four layers passed, evidence/toolkit failed on three obsolete or malformed test expectations after client profile routing changed. This candidate corrects the test contract, prepares a guarded revision-only migration with local profile seal, explicit old-state backup, fixed public gateway smoke and rollback; updates registry check to 0.6.0. Exact CI required before apply. See [migration](docs/c004-profile-migration.md).

## Prior checkpoint

# C004/C008 — restricted model gateway integration candidate

Exact six-layer product CI for b1920ea [48913111613](https://github.com/kotaru34/tethys-search/actions/runs/48913111613) passed. Private/Tor search now has opt-in gateway, root broker, runtime seal, native client 0.6.0 and end-to-end mocked role/profile contract tests. See [integration](docs/c004-profile-gateway.md). Production is still ef8e35e/native 0.5.0. Next exact CI and coordinated migration, including local seal and public profile smoke; no actual router outage claimed.

## Prior checkpoint

# C004/C008 — synthetic router regression passed; restricted search backend candidate

2026-12-12: synthetic router CI [48912765934](https://github.com/kotaru34/tethys-search/actions/runs/48912765934) at 5a7b4d6 independently checked logs: all 11 actual XFRM/nftables checks true, including encrypted positive control, missing SA/policy no cleartext, route/mark loss rejected, Standard positive/continuity, and cleanup. No real router change. Actual outage explicitly deferred; no claim of live router packet proof.

New unconnected private/Tor text search backend: explicit admission default empty, bounded existing C004 pools, deterministic profile-tagged ranking, direct root-only fixed worker endpoint, runtime identity checks, no fallback/retry/uploads. No gateway/native wiring or production change yet. Require exact CI; next integrate model-only profile path and reviewed migration with rollback, separate onion-index policy. See [candidate](docs/c004-profile-search-candidate.md).

## Prior checkpoint

# C004 — router read-only audit and isolated XFRM regression candidate

2026-12-12: operator explicitly excludes outage injection or tunnel interruption on the actual upstream router. Read-only review of operator-supplied runtime output confirms marked lookup to the intended XFRM interface; actual scoped forward kill-switch rejects every alternate egress for the fixed private guest source/inbound pair before shown accept rules; no observed flowtable or earlier broad established/related acceptance in supplied dump; outgoing IPv4 ESP tunnel policy matches the interface ID. The router is an XFRM interface, despite VTI-style naming. StrongSwan documents that XFRM interfaces drop traffic without matching policies/SAs (https://docs.strongswan.org/docs/latest/features/routeBasedVpn.html). The rule counter being zero is not proof of actual fault behavior; a secondary subnet-wide WAN reject has nonzero counts, not attributed to this guest. No full alternate table inventory, complete NAT/marking ruleset or real outage packet observation was provided. Guest-side configured source binding and existing DNS/SSRF isolation remain necessary. No actual addresses, SPI, host/interface names, or raw rules exported to Git.

New CI-only synthetic fixture uses Linux namespaces, XFRM ESP and nftables with a synthetic equivalent kill-switch, two positive controls (ordinary WAN and encrypted roundtrip), missing SA, missing policy, route loss, mark loss and ordinary WAN continuity. No real router, provider or private data. This is evidence for equivalent kernel mechanisms, not a live router outage or a complete configuration clone. Exact CI required before considering restricted profile admission. No production or native registry changes. Actual router outage explicitly deferred; admission must remain separate, fail closed with no fallback.

Prior baseline test-only correction 3bdd571 exact six-layer CI [48911558681](https://github.com/kotaru34/tethys-search/actions/runs/48911558681) succeeded. Next: verify synthetic fixture, prepare separately reviewed profile-bound gateway admission, and retain actual external outage as an explicit limitation, not an accepted live test. No router command requested.

## Prior checkpoint

# C004 — live baseline observed, external gates pending

2026-12-12: operator baseline at 378dc7e31a19b7d636ec65c625d0ed9cf8fad816 returned profile_baseline_observed_external_gates_pending. All 26 installed/local checks and all three exit checks true. Standard distinct public IPv4 473 ms, Private expected exit 496 ms, Tor verified 1311 ms. Private Wikipedia search 1 attributed result/377 ms; Tor 1/1022 ms; official Tor Project onion page HTTP 200/3063 ms. No RFC control needed. Production ef8e35e unchanged; gateway Private/Tor denied. This is live operator evidence, not independent Sentinel or packet evidence. Exact CI 48911390995 failed in the new RFC control test because plain Mock lacked __enter__; other five layers passed, final job skipped. Correct the test to use MagicMock, require exact new six-layer CI before external-window use. No implementation or production changes in this follow-up. External router loss/recovery, packet attribution, lifecycle and broader onion coverage remain pending.

Next: optional manually controlled tunnel loss/recovery using the existing review command with --external-window after exact CI; independent router-side packet evidence required. Keep Standard and management connectivity intact; no automatic router changes or admission. Core registry verification can run independently. See [C004 profile review](docs/c004-profile-review.md).

## Prior checkpoint

# C004 — incomplete baseline; bounded diagnostic follow-up

2026-12-12: operator receipt aa40c97f: 26/26 local/install checks passed, all three metadata probes probe_unavailable, no capabilities attempted. Exact CI [48910686958](https://github.com/kotaru34/tethys-search/actions/runs/48910686958) all six layers and final result passed. No proof of route failure, no packet evidence. New candidate reports explicit interpreter/exec, DNS, TLS, curl/SOCKS, HTTP, schema and exit validation classes; distinct same-profile RFC 2606 control only on inconclusive metadata, per-profile search/onion only if that profile's exit verified. No raw network information, retry loop, configuration change or profile admission. Require exact CI and fresh read-only baseline; do not initiate tunnel loss on incomplete baseline.

## Prior checkpoint

# C004 — current profile review candidate after accepted C009 workload

2026-12-12: operator receipt at d3d094a2c338f8225b90ab90c0d9f77d09aeec7e reports bounded_workload_and_staged_recovery_observed. All 37 recorded booleans true; 43.56s, 175 samples; RAM 4748→4678 MiB, disk 16980 MiB, memory PSI and OOM delta zero. Cache hit 90 ms without charge, seventh local PDF denied with 17s remaining; staging rollback/forward and cleanup passed. [Exact CI 48909888653](https://github.com/kotaru34/tethys-search/actions/runs/48909888653) all six layers and result confirmed. No independent live Sentinel check or VM restore. Production ef8e35e unchanged.

C004 review candidate: actual namespaces/routes/nft inventory, same-runtime binding, public distinct exits, fixed private/Tor search and one official onion fixture, optional manually controlled external loss/recovery sequence. No router mutation, provider admission or packet proof. Require exact CI, then run read-only baseline first. See [C004 profile review](docs/c004-profile-review.md). Keep raw topology and capture outside Git.

## Prior checkpoint

# C009 — Standard observation accepted; extended workload/recovery candidate

2026-12-12: operator receipt at 8c7b83de33133f05856088d227ed0ff0cbeaf41b: standard_observed_external_gates_pending; 12/12 checks, 3/3 resource checks, 32 direct Standard results/1826 ms and 3 model gateway results/2620 ms, intervals overlap. RAM 4769→minimum 4725 MiB, disk 16981 MiB, 12 samples, memory PSI zero, OOM delta zero. Exact six layers + final CI result [48909128324](https://github.com/kotaru34/tethys-search/actions/runs/48909128324) independently checked. No independent live Sentinel check. Production ef8e35e unchanged.

New candidate: paced three-wave workload, cache/budget accounting with one synthetic principal, generated PDF-only seventh request denial, private staging rehearsal of actual saved rollback/forward bytes, resource stop and cleanup. No production changes. Require exact CI and one Search command. This does not claim independent VM restore, full rate-limit or profile acceptance. Core registry check remains separate, no reinstallation. See [C009/C010](docs/c009-c010-acceptance.md).

## Prior checkpoint

# C009/C010 — bounded Standard acceptance and handoff candidate

2026-12-12: prioritize completing the product over indefinite ranking/provider cycles. New C009 runner checks the actual accepted quality receipt, exact installed pins and rollback byte integrity, existing negative ingress gates, one concurrent pair of fixed public Standard backend/model gateway searches, resource floors, OOM/PSI and unchanged runtime. No production mutation. This is a candidate, not full acceptance; authenticated browser, registered native attachments, sustained load, external profile evidence, restart, backup restore and visual quality still require evidence. See [C009/C010](docs/c009-c010-acceptance.md). Follow-up: independent Core read-only registry verification for actual stored source 0.5.0 and native schema, with local SQLite-only fail-closed behavior and real SQLite tests. Require exact CI before running on Search or Core. Production stays ef8e35e.

## Prior checkpoint

# C006/C007 — quality runtime accepted (operator receipt)

2026-12-12: operator reports live Search `quality_runtime_ready` at `ef8e35ea61a2196ac3c2289f00c3f3061cfcc409`. Independently checked GitHub [exact release gate 48907526658](https://github.com/kotaru34/tethys-search/actions/runs/48907526658): all six layers and final result succeeded; [offline 48907526740](https://github.com/kotaru34/tethys-search/actions/runs/48907526740) succeeded. Operator receipt: 15/15 migration checks, 6/6 comparison checks, 14/14 TLS checks; OCR complete. Five public lookup observations 1099–2035 ms; target rank 1 in all four applicable cases, observed Mercury ambiguity preserved, no numeric or observed target regression. Two effective partial statuses and one exact-entity ambiguous status remain; this is not complete retrieval-quality acceptance. Lookup cache gate passed, C005 and existing runtime invariants reported unchanged. Native client remains 0.5.0; no registry update needed for additive fields. No independent live Sentinel verification in this chat; no live reverse-image comparison in this receipt, Lens/Bing Visual not admitted. Production pin stays at the exact tested revision, not this documentation descendant. Thumbnails, C005, transport and C009/C010 remain untouched.

Next: bounded public-fixture C006 comparison of visual association quality (strong/direct versus title-only and separate contextual leads), and separate native 0.5.0 attachment regression if needed. Verify existing provider scope and operator-only Lens probe contract before any public-fixture upload; no automatic retries or new provider admission. Preserve the accepted runtime; keep further work isolated and require exact-pin CI before promotion. No raw receipt, private queries, attachment data or live configuration recorded.

## Prior checkpoint

# C006/C007 — quality migration candidate

2026-12-12: exact algorithm-only release `165e5501b2ca6c5bd2bbf4c47c3aa1871ba8e74d` passed all six CI layers and result (48906473438). `66422f6e` adds pure three-file pin transition and strict release scope; `15bfac63` adds comparison-first revision transaction, reusing accepted product helpers without core restart or nginx reload. Follow-up adds operator tests for exact mutable files, drift refusal, no mutation on incomplete comparison and new lookup field/cache gate. Require a new exact six-layer gate for this revision. Live comparison and migration not performed. Production 95de012, native 0.5.0, thumbnails and C009/C010 unchanged. See [quality batch](docs/c006-c007-quality-batch.md).

## Prior checkpoint

# C006/C007 — isolated quality release candidate

2026-12-12: directly based on deployed `95de01254adf65e8285c2ae6495fe3278d3c7dc3`; selected quality changes from product development `736c805d9c6081b3b7f53c32f0380da9d85dd605` only. Native client 0.5.0 works in live chat; see [C008 acceptance](docs/acceptance/C008Product.md). C007 separates same-reference passages from real ambiguity and provider timeouts; C006 separates title-only visual leads, fixes Lens card scope and labels browser results. New same-response public lookup trial preserves actual provider status and requires observed Mercury ambiguity before claiming preservation. Prior initial C007 3/3 CI and C006 2/2 triggered CI passed; intermediate Lens fixture error corrected. Run exact six-layer release gate on this branch before live trial. No runtime, thumbnail, C005, provider admission, native registry or C009/C010 change. See [quality batch](docs/c006-c007-quality-batch.md). Production remains 95de012; no migration prepared or performed on this branch yet.

## Prior checkpoint

# C003–C008 product completion — recovery, existing Core client and second release gate

2026-12-11: exact product gate `439dc8f48e365cf3edab6f3bee053ca5a2f91f7e` passed all six layers and final result (48879724597). Follow-up `3101dd2712a43629b20f7c5a909af6afdcb90207` fixes explicit rollback with stopped core and checks enabled socket inventory (3/3 CI passed). `182f14a4ac7c7829d955e41eed50e8ff4c60e233` passed Evidence 48882158744: 392 Python tests, 8 actual isolated worker jobs, 4 internal thumbnail broker checks, 15/15 family TLS. `840c398f9357472608ec4e6a47315f3e966cbb10` adds existing-client Core check (3/3 CI); `a95e1cef915a47767f6d59cba8ada4cb311f81c2` adds per-engine coverage and before/after CSE; `c7edb0db4673589e25e4f7442dc7b8eb79466637` fixes version metadata according to v0.13.4 Dockerfile (Native 48883034110, 22 tests and actual schema passed). Evidence discovery failure on those two latter revisions fixed at `9c14d1e2d556e13745efb8138d93135421cd30e8` by invoking the independent CSE CLI instead of changing test sys.path. Second exact release gate requested with diagnostic timeout handling and operator sequence. No guest or registry mutation, no C005 change, no native thumbnail HTTP admission, no live CSE/coverage observations yet. C009/C010 untouched. See [release gate](docs/product-release-gate.md), [operator sequence](docs/c006-product-migration.md).

## Prior checkpoint

# C003–C008 product completion — internal thumbnail runtime and exact release gate

2026-12-11: prior nested C005 lock fix `e3552fffcfa40508b97556d22433d5662c9715fd` passed 3/3 CI. `dc71f18eadd3d7da7aca72512ab9d0f9ab5daa41` adds internal combined thumbnail_live operator/backend under one existing lock (3/3 CI); `95952efb3ebf8e3f980d23fd64e2e3595193eab0` adds fixed public guest trial (3/3 CI, not executed on guest); `252ffc24c3da291cfbbe1141d6014a23f399e8d9` adds native URL-grant denial smoke and attributed lookup acceptance (3/3 CI). `d7d462c046e602b9ab5d3a116e13a1d3e37e4358` shares Gateway active lane with bounded internal thumbnail dispatcher; Evidence 48879411818 logs show 389 Python tests and 15/15 product family checks. No HTTP thumbnail admission; gateway/bridge listener still sequential. `439dc8f48e365cf3edab6f3bee053ca5a2f91f7e` introduces [exact release gate](docs/product-release-gate.md), run 48879724597: all six reusable layers and final result passed (jobs 150317807554, 150317808120, 150317808212, 150317808229, 150317808312, 150317808448, 150319740194). Use the exact release pin after the complete gate passes, not a documentation-only descendant. No guest or registry mutation, no C005 or router revision change, C009/C010 not advanced.

## Prior checkpoint

# C003–C008 product completion — browser acceptance, thumbnail budget and lock review

2026-12-11: `67d14060c4def1247bbbbb4735f0bf01bee78dd7` passed all three triggered workflows; actual Chromium 48873593463 reported 6/6 synthetic flow checks (URL/crop, no external browser requests, local canvas/attachment cleanup, distinct scenes, text-only rendering, 429 no retry). Prior fieldset assertion failure was in the test, not the disabled controls. `08b32f0ce22d69c0f44d8f399fcf01d147cc20a9` adds same-chat bounded thumbnail RAM cache and nonqueueing admission (Evidence 48873854283, 369 tests passed; Quality failed on compound Docker runtime invariant). `73e0fa131f3ca26ede5f5c30950ef888fe220c82` adds aggregate-only JSON and markup thumbnail coverage (3/3 CI passed). `b2cdca3bea31d26c0c9f83d4da587c105840e73e` compares the complete Docker mount inventory independent of enumeration order, reports separate invariant booleans; 3/3 CI passed. `69d95b47f029433ed7f3b68818cd86de65e03c6c` handles exact pre-entry C005 lock contention as c005_busy, not a fatal fault; `e3552fffcfa40508b97556d22433d5662c9715fd` fixes nested non-reentrant C005 lock in product apply while retaining all verification checks. Last two need completed exact-pin Evidence/Quality confirmation at this review. Thumbnail route remains disabled; coverage has not been measured on live results, shared worker scheduling not connected. No native registry mutation, no guest/router commands, no live CSE diagnosis. C005 source/runtime unchanged. C009/C010 not advanced. See [thumbnail design](docs/c003-thumbnail-candidate.md), [product migration](docs/c006-product-migration.md), [family visual](docs/c006-family-visual.md).

## Prior checkpoint

# C003–C008 product completion — integration and failure-path verification

2026-12-11: previous product pin `3a71a183aca93021d6ffd4ff70e6af9858c1acde` passed 3/3 CI. New integration work: `b2633630b726d038869d9d68d58144f09f8258de` loaded-settings and rollback gates (3/3 CI); `e27173e5edfb096fdee7c7f547067f7cfd617fcb` real systemd/TLS family flow (348 Python tests, 4 Node tests, 15/15 product family checks, Evidence 48855854073); `b0d8cac4ef77b4c93856fa84bfc07ebce7704fca` CSE configured metrics and partial diagnostics (3/3 CI); `9d334d4ad1c02da01ee574e13232e501841f422c` bounded thumbnail core (3/3 CI, HTTP route still disabled); `fee5983706c6af0d79dadef8d715d2ac0653ad13` same pinned isolated SearXNG container settings apply/rollback (Quality 48857124916 passed, all six reported transition booleans true). Follow-ups add C004 process binding/network failure classification, temporary-file end-to-end migration state-machine tests, failure receipt, and actual Chromium synthetic family workflow; require exact-head CI before promotion. No guest or router commands executed. Native registry updater remains separate, safe thumbnail route and live provider/browser/external router acceptance still pending. C009/C010 not advanced.

## Prior checkpoint

# C003–C008 product completion — coordinated migration and profile observation

2026-12-11: exact product migration candidate `41c10744ebcc5ce0ad70db99aa020664dd016a46` passed Offline (48679068571), Quality (48679068602), Evidence (48679068531), including existing real isolated nginx/systemd/TLS fixtures. These fixtures do not execute the full new product migration. Follow-up adds browser crop/local preview and bounded response streaming, distinct scene provenance, and read-only phased external C004 observation. At `0825ea9e312f81e6b4f9ab7aeab109b0a746f9de`, Offline and Quality passed; Evidence pending at review. Further lock/schema hardening needs exact-head CI. Native `/image` remains denied; no safe thumbnail proxy, native registry updater integration, live CSE diagnosis, provider/browser verification, or external router acceptance claimed. Production untouched. C009/C010 not advanced. See [migration](docs/c006-product-migration.md), [family visual](docs/c006-family-visual.md), [C004 observation](docs/c004-external-observation.md).

## Prior checkpoint

# C003–C008 product completion candidate — URL and family browser visual search

2026-12-10: CSE health/diagnostics, consent-bound public image URL input, native URL integration and authenticated same-origin family reverse-image page with native footer link variant. No live mutation. Exact CI and coordinated Evidence/transport/settings/native upgrade required. See docs/c003-cse-diagnostics.md, docs/c006-url-visual.md, docs/c006-family-visual.md. C009/C010 not advanced.

## Prior checkpoint

# C003–C008 product completion candidate (CSE diagnosis)

2026-12-10: branch based on accepted Q20; structured engine failure and read-only Google CSE diagnostics. No guest mutation. See docs/c003-cse-diagnostics.md. C009/C010 intentionally not advanced.

## Prior checkpoint

# C008Q19 — lookup relevance candidate; Q17 production confirmed

Sentinel #142 Search sequence 1 confirmed production Evidence `58483368b8017d904488730ffca68edf3618bc1f`. Core relay sequence 1 failed sudo authentication; no Core mutation. Q19 candidate adds source-role ranking, minimal query instruction, Seznam fast-pool candidate and cache telemetry/longer conversation TTL. See docs/q19-lookup-relevance.md. No production deployment. Require exact-pin CI and guest trial.

## Prior checkpoint

# C008Q15 — Q14R deployed; post-retrieval acceptance candidate

Sentinel #141 sequence 5 authenticated and completed exit 0. Production C005 2033cf64f69c7539de44d2ae2ffe95d45263629e; Evidence e49af62e8df9dff008a1dcbd87f0a6749d2d5418; local 8/8 and TLS 14/14; real OCR and fast lookup 746 ms, partial Google CSE refusal; fetch origin refused caching and no phantom continuation. Native tool update remains pending on Tethys Core. Q15 candidate adds three separate bounded public guest probes for cache, visual and extended categories; no production mutation in this candidate. See docs/q15-post-retrieval.md.

## Prior checkpoint

# C008Q14R — recovery successful; retry candidate, production Q10 restored

Operator receipt: C005 adcd6be9f94a769874615bc0720a886d76264f90, Evidence b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193, fault archived, rolled_back. Confirmed C005 object absent in production evidence database. This explains the preflight failure; no proven OCR algorithm failure. Actual post-rollback standard search not independently verified. Do not retry 91ac583. New retry candidate imports both independent Git pins before service interruption, validates parity in actual production repo, executes real preflight and synthetic OCR before resuming sockets, preserves safe first-failure and rollback diagnostics, uses fresh C008Q14R-state backup. Original backup/archived fault untouched. Added real separate-Git-object regression and isolated systemd OCR fixture. Require fresh exact-pin CI and review before any migration. No production mutation in this commit.

## Prior checkpoint

# C008Q14 — coordinated retrieval runtime candidate

Q13 guest receipt reviewed (see prior checkpoint). C005 runtime separated from accepted old revision into q14-c005-runtime at `2033cf64f69c7539de44d2ae2ffe95d45263629e`; Offline and C005 browser CI passed. Evidence candidate contains identical Fetch modules, 160k internal snapshot / 48k public window, origin freshness enforcement, Q13R lookup and consent changes, and coordinated rollback-capable migration script. No production mutation. The new migration is a candidate; require all exact-pin CI, including migration unit tests, before operator rollout. Actual migration and rollback across running guest services have not been tested. New providers remain unadmitted. See docs/q14-coordinated-retrieval.md.

## Prior checkpoint

# C008Q13R — guest result reviewed; follow-up candidate

Q13 guest exact pin f30953bc0ba60d970faf5446f6d81c048065ab60: all five postflight checks true. Fast entity 755 ms / 794 JSON chars / 1 excerpt / expected target absent; ambiguous 669 ms / 1592 chars / 5 excerpts. Baseline 1882 and 2122 ms on different cases. All observed cases partial with provider refusal; no paired speedup established. IQDB public fixture HTTP 200, five candidate references; relevance and ordinary attachment admission not verified. Lens stopped on two eligible reject controls, four matching continuations; no results. Follow-up adds one ordinary validated reject choice, Wikipedia in fast standard pool and precise provider refusal metadata. No deployment. Isolated C005 runtime pin 2033cf64f69c7539de44d2ae2ffe95d45263629e on q14-c005-runtime; coordinated migration still pending. Require exact-pin CI before new guest trial. No automatic provider expansion.

## Prior checkpoint

# C008Q13 — candidate CI accepted; guest comparison next

Exact tested pin `f30953bc0ba60d970faf5446f6d81c048065ab60`.
All five CI workflows passed: [Offline](https://github.com/kotaru34/tethys-search/actions/runs/48601653548),
[Quality](https://github.com/kotaru34/tethys-search/actions/runs/48601653822),
[Evidence](https://github.com/kotaru34/tethys-search/actions/runs/48601653605),
[Native](https://github.com/kotaru34/tethys-search/actions/runs/48601653655),
[Toolkit](https://github.com/kotaru34/tethys-search/actions/runs/48601653523).
CI is not live provider acceptance. Operator next action, on Search VM:

```bash
cd /opt/tethys-search-q &&
REV=f30953bc0ba60d970faf5446f6d81c048065ab60 &&
sudo git fetch origin q13-fast-lookup &&
sudo git checkout --detach "$REV" &&
test "$(sudo git rev-parse HEAD)" = "$REV" &&
sudo python3 -B scripts/c006_c007_q13_batch.py --revision "$REV" --public-visual
```

This updates only the separate candidate checkout, compares four fixed
public lookup cases on the existing approved Standard endpoint, and
probes IQDB and Lens using existing public fixtures. No production
checkout/config/service update, no user attachments, no promotion.
Review compact JSON receipt (including failed/blocked provider results)
before deciding provider admission or performance claims. Q12/C005
coordinated migration remains pending. Documentation-only checkpoint
does not replace the exact tested code pin.

## Prior checkpoint

# C008Q13 — fast lookup and visual lead candidate; no production mutation

Date: 2026-12-10 Europe/Berlin. New Q13 branch contains fast lookup,
compact topic groups, native lookup-first guidance, latency diagnostics,
visual source lead ranking and short same-chat visual result cache.
IQDB public-fixture-only candidate; Lens remains unaccepted. See
[Q13 notes and benchmark](docs/q13-quick-visual.md). Q12 exact-pin
Evidence and C005 browser CI passed, but production migration remains
pending. Gateway now consumes explicit freshness/media metadata; old
C005 does not supply freshness and is not cached by this candidate.
No deployment or actual chat performance claim. Run exact-pin CI
before any read-only guest benchmark; require review before migration.

## Prior checkpoint

# C008Q12 — retrieval quality candidates; production unchanged

Date: 2026-12-10 Europe/Berlin. Operator reports updated C008OW2 native
tool now useful in actual chats, including reverse-image discovery and
follow-up source research. Actual scanned PDF handling not accepted.
C008OW2 exact-pin CI all passed. New retrieval/cache/budget/video/PDF OCR
candidate `07469bd131c14a07f230104b5eb13b85c9cd723c` on evidence branch;
separate C005 extraction/media/freshness candidate
`69df1a9791f37f1d2ec205b308368a008398a83c` on q12-retrieval-c005.
See [Q12 details and CI](docs/q12-retrieval-quality.md).
No production mutation. C005/evidence/transport accepted pins unchanged.
C005 freshness/media and increased extraction limit must be integrated
with evidence before rollout; final CI and reversible migration pending.
No operator command yet. Q11 candidate retained separately.

## Prior checkpoint

# C008OW2 — real chat attachment failure; native adapter repair candidate

Date: 2026-12-10 Europe/Berlin. Operator reports standard search, tech,
lookup, fetch, image and video chat tests worked; PDF and reverse_image
failed with invalid_request_or_context. No actual attachment acceptance.
Original synthetic PDF smoke did not exercise the native attachment bridge.
Shared native schema can cause extra arguments rejected before attachment
resolution. Exact original arguments/context not independently captured.
Reviewed actual v0.13.4 middleware (messages[].files, native extra params,
user_message_id and replay) and Chats/Files owner-filtered lookups.
Repair pin `b7003c134e6ac0da90e993f277ce5267d166c4cd`: harmless extra
attachment arguments normalized, visual mode defaults to visual_similarity,
specific safe error codes, current message files/local references,
deduplication and original current-turn DB recovery. No provider or Search
VM changes. Prior narrower native CI passed; final [native CI](https://github.com/kotaru34/tethys-search/actions/runs/48441181996)
and [evidence CI](https://github.com/kotaru34/tethys-search/actions/runs/48441181980)
pending at recording; [offline](https://github.com/kotaru34/tethys-search/actions/runs/48441181976)
passed. Require green before replacing existing Workspace Tool code.
Do not rerun installer or modify model settings. Build locally with
python3 scripts/build_owui_tool.py --out owui-import at exact pin.
Edit existing tethys_search tool, replace its Python content with
owui-import/tethys_search.py, save. Import UI creates new tools; do not
attempt duplicate import. Retest each operation in separate new chat,
ordinary attached single PDF or image, no model file paths/IDs. Report
safe error code if any. Preserve previous tool code for rollback.

## Prior checkpoint

# C008OW1 — real Open WebUI container smoke accepted; chat registration pending

Date: 2026-12-10 Europe/Berlin. Operator receipt at exact native code
`f715d04d3460b1fc76609f1b40d54e3e7cc0692f`: export_ready,
owui_client_ready, configured=true, owui_workstation_ready, AI temporary
directory removed. All 8/8 container checks passed: tech (5 results,
2126 ms), image (3, 1948 ms), video (3 indexed results and 3 page
references, 3204 ms), lookup (1 evidence passage, 5011 ms), fetch
(HTTP 200, 5718 ms), synthetic PDF (1 page), Private blocked, Tor blocked.
Generated tool SHA-256 e95f2a217dae2a4e3ee9d5c7e4fbc27546b92c0f4b9346e09b1e11e2e155e139.
Actual package metadata version reported unknown; verify UI version,
not a proven mismatch. No real chat call, actual DB-backed PDF attachment,
or visual upload yet. Operator evidence, no independent Sentinel verification.
No Search VM mutation; accepted runtime pins unchanged. Do not rerun
installer for this successful receipt. Next: import
owui-import/tethys_search.json, attach Tethys Search to Yuki with Native
function calling, disable duplicate built-in web search only, verify
real chat calls, source/status events and attachments per
[runbook](docs/c008-open-webui-native.md). Q11 remains a separate
CI-passed candidate; defer live trial until native chat acceptance.

## Prior checkpoint

# C008OW — native Open WebUI Tool and interactive installation candidate

Date: 2026-12-10 Europe/Berlin. Operator's C008Y shell setup failed
at search_export; user clarified preference for native Open WebUI.
Primary integration now native Python Workspace Tool; no MCP server
or shell invocation by model. Code `f715d04d3460b1fc76609f1b40d54e3e7cc0692f`.
[Runbook](docs/c008-open-webui-native.md). One shared search_web
function, native PDF/inline image attachment adapter, status/source
events, deterministic import JSON. Interactive workstation SSH/SCP
through existing admin connections, normal sudo, actual open-webui
container smoke and config persistence only after success.
[Native CI](https://github.com/kotaru34/tethys-search/actions/runs/48431311666)
passed (12 tests, pinned upstream v0.13.4 schema conversion, one function
14 model-visible fields); [offline CI](https://github.com/kotaru34/tethys-search/actions/runs/48431311370)
passed; [evidence lifecycle](https://github.com/kotaru34/tethys-search/actions/runs/48431311319)
passed (verified via GitHub Actions on 2026-12-10; all three workflows completed successfully at the exact code pin). No production mutation.
Next: one workstation setup, import JSON through Workspace -> Tools,
attach to Yuki, disable duplicate built-in web search for that model/chat,
verify actual native function calls and attachments. Q10 server pins
and Q11 candidates unchanged. Historical shell setup superseded.

## Prior checkpoint

# C008Y / C008Q11 — Yuki client ready for actual host test; expanded search candidate

Date: 2026-12-09. Operator additionally reports positive manual text,
image and video searches in the Q10 browser UI. All installed pins
from [C008Q4e](docs/acceptance/C008Q4e.md) remain unchanged.
Client revision `43b956f8d78887c2a26fb5ee2cc20ab05d1366dd`: single search_web toolkit and native
adapter, exact result budgets, in-process rate pacing, one
workstation-mediated installation and actual AI-host smoke.
[Client CI](https://github.com/kotaru34/tethys-search/actions/runs/48427143844),
[full evidence lifecycle](https://github.com/kotaru34/tethys-search/actions/runs/48427143358)
and offline suite all passed. [C008Y runbook](docs/c008-yuki-toolkit.md).
Next operator action: run the one workstation setup command with
existing SSH targets and toolkit account. No Search VM update.
Actual toolkit/native registration remains pending receipt.

Independent Q11 revision `c7288aba525bf87babf681cfd1ab96fcdb71c24a`: Science/News/Packages/Community
disposable candidate, bounded Reddit web references, Lens consent
structural diagnostics and local HTML/HAR exposure audit.
[Q11 research](docs/q11-research-candidate.md), [pinned image boot CI](https://github.com/kotaru34/tethys-search/actions/runs/48427924904) passed. [Q11 evidence lifecycle](https://github.com/kotaru34/tethys-search/actions/runs/48427923436) and [offline CI](https://github.com/kotaru34/tethys-search/actions/runs/48427923698) also completed successfully at the exact Q11 pin; still not deployed.
No live Q11/Lens trial, browser packet acceptance, or production
promotion. Defer guest command until client receipt. Browser visual
UI and external Private/Tor acceptance still pending.

## Prior checkpoint

# C008Q4e — Q10 Standard quality promoted; production acceptance passed

Date: 2026-12-09. Operator receipt at `b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193`: `standard_quality_promoted_optional_providers_review_pending`, postflight completed. Local 12/12, TLS 14/14, service imports 3/3. Shared Q10 Tech API returned DDG/CSE/Seznam/Yahoo; video pool YouTube + SepiaSearch, 5 indexed results + 4 page references. Fetch, PDF and Quick Lookup passed. [Production acceptance and current pins](docs/acceptance/C008Q4e.md). Evidence checkout now pinned at this revision; C005 and transport pins unchanged. Retain both backup directories; do not reapply the migration. Remaining: Lens consent schema, browser visual UI and thumbnail privacy, additional categories, actual Yuki integration and external Private/Tor recovery acceptance. No operator action needed for this receipt.

## Prior checkpoint

# C008Q4d — live trial accepted, promotion rolled back; cached retry prepared

Date: 2026-12-09. Real guest trial at a48674058c5e45235b7793d2bb4eda655420efb0 passed 10/10 outer and 6/6 browser checks; CSE, CSE Images, DDG and shared quality succeeded. SepiaSearch selected with YouTube; Lens consent GET 200 then schema rejection. Promotion acceptance failed and rollback reported restored. [Detailed acceptance and retry](docs/acceptance/C008Q4d.md). Runtime retry revision `b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193`: fix restrictive git checkout umask, repair tracked source readability only, service-identity import checks, retained incremental acceptance diagnostics and cached trial reuse only after exact baseline/code checks. [Quality/real boot CI](https://github.com/kotaru34/tethys-search/actions/runs/48423393745) passed; [evidence CI](https://github.com/kotaru34/tethys-search/actions/runs/48423393699) must finish successfully before retry. Previous backup preserved; separate retry backup. No further provider trial or Lens upload. No production mutation by agent. Original exact failure remains unconfirmed.

## Prior checkpoint

# C008Q4c — pinned image startup verified; retry prepared

Date: 2026-12-09. Runtime code `a48674058c5e45235b7793d2bb4eda655420efb0`; CI-only follow-up `4334614af12a233901636d88743bbf64542438cd` runs fixture as root, matching guest and allowing cleanup after the image entrypoint changes mount ownership. [Real pinned-image boot CI](https://github.com/kotaru34/tethys-search/actions/runs/48422163604) passed both trial and production configurations; 33 engines. [Evidence lifecycle CI](https://github.com/kotaru34/tethys-search/actions/runs/48421930851) at runtime revision must be green before migration. No live guest retry or production change yet. Use exact runtime revision in [runbook](docs/q10-promotion.md). Original guest exception was not retained; Qwant dependency defect is verified, not a proven historical stack trace.

## Prior checkpoint

# C008Q4b — corrected bounded Docker log rotation

Date: 2026-12-09. Code revision `a48674058c5e45235b7793d2bb4eda655420efb0`. Q4a pinned upstream merged network dependency check passed for 33 engines. First real pinned-image CI startup was blocked before SearXNG by Docker local logger: compression cannot be enabled when max file count is 1. Corrected both guest and CI trial log rotation to max-size=1m, max-file=2. This was an additional fixture/diagnostic error, not evidence of the original guest cause. Actual new [quality/boot CI](https://github.com/kotaru34/tethys-search/actions/runs/48421930434) and [evidence CI](https://github.com/kotaru34/tethys-search/actions/runs/48421930851) must succeed before trial_apply. No production mutation. See [runbook](docs/q10-promotion.md).

## Prior checkpoint

# C008Q4a — trial boot failure diagnosed; revised migration pending

Date: 2026-12-09. Operator receipt at 60039b641831c48d3482780f80d00482f2d895aa: trial_html_readiness; C005 before/after and trial cleanup true, no production mutation. Previous test did not preserve startup logs, so exact guest exception remains unconfirmed. Pinned upstream settings and network initializer demonstrate a real dependency defect: qwant videos references network qwant, while qwant web is absent from the whitelist. Disabled engines still participate in network initialization. Explicit outgoing.networks.qwant={} supplies the ordinary default HTTP client without adding an engine, host network, proxy or route. Initial engine-level empty-map override did not replace upstream scalar during recursive merge; the actual upstream merge test caught it. Corrected code revision `08e7d7b5acdde3a14b6df22e852ef17f09ff6573`. New CI includes both actual upstream merged-reference validation and real pinned-image startup (trial and production, no external search traffic). Trial now retains bounded local logs until cleanup and returns sanitized diagnostic indicators, running/exit/OOM state and readiness observations. [Runbook](docs/q10-promotion.md). [Quality CI](https://github.com/kotaru34/tethys-search/actions/runs/48421497783), [evidence CI](https://github.com/kotaru34/tethys-search/actions/runs/48421497889). Require success before applying. Same existing checkout, same trial_apply workflow; no rollback needed for failed pre-mutation trial.

## Prior checkpoint

# C008Q4 — Q10 shared quality and promotion candidate; live trial/apply pending

Date: 2026-12-09. Code revision `60039b641831c48d3482780f80d00482f2d895aa`. Candidate adds CSE
defaults, language-aware existing C008 API, broad video probe and
evidence-based default selection, one bounded API video-page fallback,
normal Lens consent form/session, and reversible Standard + C008
migration. [Runbook and research](docs/q10-promotion.md).
Final code CI pending at time of checkpoint; do not run migration until
all workflows succeed. See exact [evidence CI](https://github.com/kotaru34/tethys-search/actions/runs/48419008692).
No production mutation. The previous Q3 accepted pins remain active;
the proposed migration changes Standard settings and evidence pin only
after live trial gates, with backup and rollback. C005 and transport
pins remain unchanged. No new permanent services. Lens, browser visual
UI, actual remote AI integration and Private/Tor acceptance remain open.

## Prior checkpoint

# C008Q3 — live quality trial accepted; production promotion pending

Date: 2026-12-09. Operator receipt for code 47fc83f6a84ced230dbdc67c30cb45eb726b49ea: candidate_batch_completed_review_required, 10/10 infrastructure and 6/6 browser checks. Google CSE and CSE Images verified from real Standard VM (20 results each). Candidate native target rank 1 in seven navigation tests; remaining relevance issues include V100/V100S, utility entity confusion and duplicates. Lens blocked by provider consent redirect, no matches. [Detailed acceptance](docs/acceptance/C008Q3.md). No installed runtime modified. Next: reviewed reversible shared production policy migration, conservative ranking fixes, normal Lens consent research, browser visual UI. All three accepted runtime pins remain unchanged.

Operator additionally approved ordinary external-provider consent flows for intended requests and requires broad video discovery, not YouTube-only; resource optimization is a standing requirement. See [video discovery research](docs/video-discovery-research.md) and [AGENTS.md](AGENTS.md). No runtime change.

## Prior checkpoint

# C008Q2 — Q01–Q08 candidate implemented, CI accepted, live trial pending

Date: 2026-12-07. Code revision `47fc83f6a84ced230dbdc67c30cb45eb726b49ea` (seven implementation commits). All three workflows succeeded: [91 baseline tests](https://github.com/kotaru34/tethys-search/actions/runs/47718815938), [25 focused quality tests and pinned upstream settings merge for 26 engines](https://github.com/kotaru34/tethys-search/actions/runs/47718815924), [207 evidence tests plus actual systemd/IPC/nginx TLS/install/rollback fixtures using simulated upstreams](https://github.com/kotaru34/tethys-search/actions/runs/47718815960). Focused tests overlap the evidence suite; do not sum them as unique tests. No live provider or guest acceptance from CI.

See [candidate research, implementation, limitations and one-command guest trial](docs/q01-q08-candidate.md). Next action: separate root-owned `/opt/tethys-search-q` checkout at the exact code revision, run the bounded public Standard trial. It creates a temporary pinned-image container (no published port), compares current vs candidate, and removes only its owned container. Optional explicit public Lens fixture upload. Do not fast-forward or merge any of the three installed runtime checkouts. No production config, Caddy, inference, memory or router change; no private/Tor payloads. Review the receipt before choosing promotion, and preserve the original C003 settings invariant in a reviewed migration rather than editing the running settings ad hoc.

## Prior accepted checkpoint

# C008Q — Search VM accepted; live quality baseline recorded

Date: 2026-12-07. Current checkpoint supersedes the historical C005 heading below. Do not fast-forward or merge any installed runtime checkout.

- /opt/tethys-search: accepted C005 revision adcd6be9f94a769874615bc0720a886d76264f90. External Private/Tor router/reboot gates remain pending.
- /opt/tethys-search-evidence: permanent local C008 revision 1fba66fedc54a082f3b7ff4c7cbb0ac10f2758f7 accepted by operator, 14/14 checks; both services active; structured Quick Lookup verified. C006 Yandex visual references accepted on public and local photos, but exact product identification failed the local-photo quality review. No shopping/availability guarantee.
- /opt/tethys-search-transport: installed revision 317d8e3afda30cc84d63066b1d4da2f4bd2940d7 accepted, 19/19 checks; two exact remote routes and Unix bridges active; TLS/PDF/search and role boundaries verified locally. Both CI workflows passed. Original preflight 8/8 at 4abe8e5a074e70b05d7f00f3a57d55285e108976.
- C008Q benchmark 4124197d69b682ad9187d84ae3d14f334246a3e6 completed on guest: DDG relevant, Seznam/Yahoo promising, Bing web irrelevant on FRR, Brave blocked; Google/CSE not loaded due to prior C003 removal. Client reranker mixed quality. See [C008Q receipt](docs/acceptance/C008Q.md).
- User direction: Yuki is a trusted partner; stop expanding privilege architecture. Personal/family native browser SearXNG is a first-class product interface, sharing useful search quality and privacy features with Yuki. No tool-for-tool UI mirror required.
- [Google Lens research](docs/google-lens-research.md): credible normal browser upload integrations and unofficial structured adapters found; no live upload or promotion yet.
- Operator approved Q01–Q08 functional requirements and plan. Standing research-first provider integration rules and trusted-partner/browser product model recorded in [AGENTS.md](AGENTS.md), commit f3260101b3b485a20ff6a7ca67ac620a6e9cb8a2. Research existing projects, forks, source code, current real-world usage, pitfalls and fixes before choosing any provider approach; carry evidence into large implementation batches.
- Next large batch: shared engine/language/ranking tuning, controlled CSE trial, Tech/Git fixes, browser compatibility and bounded Lens candidate. AI client can use existing API; actual AI-side acceptance still pending. All three installed Search VM checkouts remain pinned. External Private/Tor and C009 resilience acceptance remain open. See [remote runbook](docs/c008-remote-transport.md) and [local receipt](docs/c008-local-gateway.md).
- Never place private topology, credentials or photographs in Git. Operator receipts are not independent Sentinel verification.

## Historical checkpoint record

# C005 — bounded fetch and offline Chromium candidate passed CI; operator apply pending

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

Next operator action: attach/identify dedicated unmanaged/down second NIC on the existing private transit in PVE, confirm external router policy is fail-closed, then fast-forward to reviewed C004 revision and run sudo python3 scripts/c004.py apply. Actual NIC, static IPv4/prefix, gateway, public DNS, expected VPS exit IPv4 and private path MTU are interactive inputs, never Git data. Operator-provided diagnostics confirm an available unconfigured second NIC, subnet-wide PBR with a dedicated routing table, an active tunnel default and a normal-WAN reject rule. No private addresses or live configuration are committed. Address reservation and strict upstream failure behavior still need confirmation. New candidate propagates the operator-selected MTU (default 1400) to veth links and the uplink route, verifies the NIC can carry it, checks candidate IPv4 via DAD before assignment and requires gateway ARP reachability. It retains the original physical NIC MTU. No router changes performed. MTU/DAD revision f7e33fd0a0b1e7c5bbc0086fbdf93732f5cffa7a passed [offline suite](https://github.com/kotaru34/tethys-search/actions/runs/47678097436) and [synthetic namespace integration](https://github.com/kotaru34/tethys-search/actions/runs/47678097449), 83 tests, no failures/errors/skips; fixture verified 1400 path MTU, DAD success for unused address and rejection of an occupied address, and retained previous gates. Live operator apply followed; see the result below. Runner refuses invalid state, same standard/expected exit, absent router confirmation, resource or C003 receipt mismatch; local gates and rollback in the same transaction. Expected success status local_ready_external_router_test_pending, not full privacy acceptance. Upstream tunnel-loss proof, reboot/Docker restart, actual provider/onion coverage, arbitrary-URL/Chromium SSRF and future authenticated gateway binding remain unverified. No user payloads before these relevant gates.

## C004 first live apply — operator evidence

Applied revision 4740aba045f99841b367af6dc9740b51492349c6; 83/83 offline tests passed. Operator inspected the existing subnet PBR, dedicated active tunnel route and normal-WAN rejection, and prepared an additional narrowly scoped router kill switch. No router config, actual addresses or exit values recorded here. Actual private IPv4 exit matched expectation and differed from standard; Tor exit verified; MTU 1400, worker-to-host initiation denial, Tor no default/direct DNS, local route withdrawal fail-closed, simulated SOCKS failure without direct fallback, and Tor recovery all passed. Application search stage failed with GateError (private local core HTTP probe failed), before any per-provider result was recorded. Service stopped and standard core unchanged according to receipt. This does not establish a provider failure, nor a complete C004 deployment. External router tunnel-down proof remains unperformed.

Guarded recovery candidate accepts only this exact failed receipt and checks previous installed runtime, root-private directories, retained settings against generated settings, expected SearXNG image account ownership (upstream entrypoint changes mount ownership), unit, secret shape and actual metadata. It archives the failure, updates only managed C004 runtime code, and reuses the same network settings, secrets, Tor state and installed packages. HTTP probes now report profile/endpoint class, HTTP status, curl exit code, bounded latency and JSON content flag; body, headers and queries are not included. POST search mirrors the accepted standard smoke; search is tested before and after the network-fault gates. Failure includes bounded worker running/exit/OOM state before cleanup. No diagnosed underlying HTTP root cause yet. Recovery candidate code 30b184aca92da949723a62cb26eece31aaf66178 passed [offline regression](https://github.com/kotaru34/tethys-search/actions/runs/47679383074) and [synthetic Docker/namespace integration](https://github.com/kotaru34/tethys-search/actions/runs/47679383057); the actual pinned application and recovery on the live guest were not exercised in CI. Do not retry blindly or remove protected state. Next operator action: run revision-pinned `sudo python3 scripts/c004.py retry` from the reviewed checkout. No router/Caddy/standard changes.

## Remaining stages

C003 family UI: VM and formal Caddy edge gates passed per operator receipt; direct remote AI positive and unauthorized workstation TCP denial passed; cross-port source ACL, extended browser and category review pending; no AI DNS. C004 live private/Tor network and search gates passed; external router loss proof, live packet capture, restart and onion coverage pending; C005 fetch; C006 reverse image; C007 lookup; C008 Yuki; C009 acceptance; C010 handoff. No broad agent sudo. Host-level PVE headroom, backup and power checks remain operator-owned. License pending.

## History

[Previous checkpoint through C002U candidate preparation](docs/history/checkpoint-before-c002u.md). Read AGENTS.md, README, architecture, tool contracts, roadmap and relevant acceptance before continuing. Use Git-first one-command workflow and record actual evidence.

## C004 supervisor failure and retained resources

The previous recovery preflight refused existing C004 namespaces before changing the retained receipt. Operator diagnostics show the original service's main PID was reassigned to the Tor process, service marked started before supervisor readiness, then both supervisor and Tor were SIGKILLed on stop; both Docker workers remained in their startup shell/sleep barrier, all three managed namespaces and the dedicated NIC remained, with the C004 host firewall intact. Runtime receipt still read preflight/starting. This evidence explains the initial HTTP failure as premature readiness rather than a proven SearXNG/provider error. Prior network checks remain evidence of that attempt, not final acceptance. The candidate now uses NotifyAccess=main, removes NOTIFY_SOCKET from descendants, sends READY=1 directly from the supervisor only after both HTTP readiness probes, and checks its receipt. A durable root-owned runtime ownership marker plus ExecStopPost supports cleanup even after SIGKILL, and failure receipts verify actual cleanup rather than trusting systemctl stop. The guarded retry checks the exact prior receipt, installed legacy unit/runtime, container identity/image/network mode, namespace interface inventory and container PID namespace identity before removing known orphan workers and restoring the dedicated NIC; refuses unexpected topology or a running supervisor. It preserves secrets, Tor state, standard core and existing router/firewall. Live recovery not yet tested. No manual namespace deletion or unrelated service changes.

Supervisor recovery candidate code aa567a963a8821d1ff480147ad94637d3c6a7128 passed [offline suite](https://github.com/kotaru34/tethys-search/actions/runs/47679952848) and [real namespace/Docker and systemd fixtures](https://github.com/kotaru34/tethys-search/actions/runs/47679952998): 91 tests, no failures/errors/skips; real systemd ignored child READY/MAINPID, preserved supervisor PID, invoked ExecStopPost after SIGKILL; real synthetic network cleanup independently verified. The actual retained guest topology recovery and pinned SearXNG search still require operator evidence. Next action: revision-pinned scripts/c004.py retry; do not delete resources manually.

## C004 successful live recovery — 2026-12-06

Operator receipt at applied revision 7b9269868cd7599ee8e89b17f715536b8818ba27, completed 2026-12-06T17:37:34Z, status `local_ready_external_router_test_pending`. All 91 offline tests passed, zero failures/errors/skips. Legacy orphans cleaned. Private exit matched expected, distinct from standard; Tor exit verified; MTU 1400; worker host initiation denied; Tor has no direct route/DNS; local route withdrawal and simulated SOCKS failure had no fallback, Tor recovered, standard core unchanged. All nine HTTP probes returned 200 JSON with curl exit 0. Private Wikipedia 1 attributed result / 274 ms, Bing 10 / 482 ms; Tor Wikipedia 1 / 563 ms, Bing 10 / 612 ms; all four with no unresponsive engines. After fault tests, Wikipedia returned 1 attributed result for each profile, 42 ms private and 445 ms Tor. Ahmia returned zero results and one unresponsive engine in 20003 ms: onion index remains unresolved; HTTP 200 alone does not establish provider success. Tor package 0.4.9.15-0+deb13u1. Actual guest recovery confirms the supervisor fix and core search availability; no independent Sentinel verification of this receipt yet. No user payloads or private addressing in this record.

Remaining gates: external router tunnel loss (do not disrupt shared tunnel without explicit approval), live packet capture, guest reboot/Docker restart, future authenticated gateway/profile binding, arbitrary URL/browser SSRF, full onion coverage. Keep the guest checkout at the applied revision for `verify`; docs-only commits do not change installed runtime. Next step: verify service restart/cleanup and collect live packet evidence with fixed public probes, without touching unrelated services or external router. C005 implementation can proceed in Git after the local C004 evidence is recorded, but do not claim full private-profile acceptance or admit private user payloads before the relevant gates.

## C005 candidate evidence and next operator action

C005 implementation and strengthened Unix-socket group-access fixture: `c4534beaf556616ee60580676fa1c85e5bbfd640`. [Offline regression CI](https://github.com/kotaru34/tethys-search/actions/runs/47683046850) and [fetch validation CI](https://github.com/kotaru34/tethys-search/actions/runs/47683046898) completed successfully. 23 dedicated fetch tests plus the existing regression suite; real nftables UID isolation, offline systemd Chromium with sandbox verified, JavaScript rendering via synthetic Unix broker, blocked SSRF subresources, ads, POST and media. Pinned upstream domain snapshot: 45,437 domains. Earlier fixture failures (HTTP socket lifetime, filter subset threshold, sandbox status parsing) corrected before final green CI. Dependency wheels pinned by SHA-256. Production broker in live C004 namespaces and Debian Chromium compatibility remain live smoke gates, not established by synthetic CI.

C005 introduces transient root-orchestrated non-root broker/extractor units, no new listener, no extra LLM/DB, no change to standard search/Caddy/inference/memory/router. One active job; 128 + 768 MiB ceilings; IPv4 only. Apply requires accepted C004 receipt and active runtime, checks disk/resources, installs missing dependencies, runs fixed smoke and writes sanitized receipt. External tunnel loss, live capture/reboot, onion coverage, gateway authentication and arbitrary private/Tor admission remain pending. PDF and image upload not implemented; C006/C007 follow separately. Operator next: fast-forward to reviewed C005 main revision and run `sudo python3 scripts/c005.py apply` as described in [runbook](docs/c005-fetch.md). Do not rerun C004 or disrupt external router. Review actual receipt before claiming deployment or exposing model-facing tools.

- Candidate: Lens result-page structural counters survive the sanitized provider trace. No new Lens admission, no retries, live diagnosis pending.
