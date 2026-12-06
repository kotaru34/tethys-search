# C006/C007 candidate — offline evidence primitives

## C005 handoff (operator evidence, 2026-12-06)

C005 local receipt completed 18:24:53Z, status local_fetch_ready_external_gates_pending.
Runtime fcb82627d9c18f6148771dce758a2b0b600c06a5; acceptance adcd6be9f94a769874615bc0720a886d76264f90.
91 baseline + 23 fetch tests passed, all 12 receipt checks true. Both CI workflows at acceptance revision succeeded.
RFC 2606 returned 8007 characters in all profiles, with empty HTML title; body identity checks passed.
HTTP ms (standard/private/tor): 702/748/1020; Chromium 4103/3694/4815. All sandbox indicators true; standard unchanged.
Filter snapshot: 45437 domains. These are operator-reported single observations, not an independent benchmark.
External router tunnel loss, capture, reboot/restart, gateway auth/profile binding, onion breadth, dynamic-site coverage and full ABP semantics remain open.

## Candidate only — not a deployment

The branch deliberately does not modify C005's source inventory, root-owned installation, dependency lock, firewall, namespaces, or acceptance receipt.
Do not merge or deploy this branch to the live C005 checkout yet: C005 is revision-pinned.
No daemon, public API, package installation on guest, automatic uploads, network executor, or production root CLI is added. A one-shot offline JSON worker and disposable CI-only systemd fixture are included.

### C006

- Byte-only attachment admission (8 MiB), raster JPEG/PNG/WebP single frame, maximum 16M pixels, 2048-pixel edge.
- Rebuild into fresh JPEG canvas after EXIF orientation; discard metadata including GPS, produce SHA-256 and difference hash.
- PDF text-only extraction with strict parser, 40 pages / 48000 characters, original page labels; encrypted input rejected; no OCR or embedded attachment extraction.
- Parser calls require an external offline sandbox with hard memory/CPU/time limits. Input size alone does not bound parser expansion or execution time. Candidate worker refuses root or non-loopback interfaces; CI systemd fixture applies DynamicUser, PrivateNetwork, memory/CPU/time/task ceilings and strict filesystem protection.
- Trace.moe adapter constructs a fixed GET request only with a trusted public-URL validation/consent grant; normalizes anime ID and similarity without preview fetching.
- Grant is an internal contract, not actual authentication; no external request is executed by this candidate. No arbitrary POST or attachment forwarding. Signed/query URLs and private/Tor are rejected.
- Trace.moe is anime-specific; general reverse image search is mandatory and still open. Next adapters: SearXNG TinEye URL engine (provider test), SauceNAO/IQDB, and only supported/documented Lens/Yandex/Bing options.
- Attachment upload requires explicit destination-specific consent, fixed broker allowlist, no redirects and no public temporary file hosting.
- Sources: https://github.com/soruly/trace.moe-api/blob/master/swagger.yaml ; https://docs.searxng.org/_modules/searx/engines/tineye.html

### C007

Deterministic Unicode tokenization, bounded extractive passages, BM25, query coverage and title overlap, modest structured-source preference, canonical URL and near-duplicate suppression, up to three source-attributed excerpts, heuristic numeric disagreement.
No generated summary, no embedding model, no extra LLM. Score is relevance, not truth or calibrated confidence.
Same-profile rows are an internal contract and must come from a trusted orchestrator; the core does not fetch or authorize sources itself.
Limits: 24 sources, 48k characters per source, 16 passages per source, max 384 passages, 300–6000 evidence characters. Metadata adds to JSON size. No stemming or deep entity resolution; query-focused screening scans the full bounded document before retaining the best 16 passages per source. Numeric disagreement is a heuristic only, not fact checking.

## Remaining production gates

1. Hash-lock parser wheels for Debian 13 CPython 3.13 amd64 and test resource-limited offline systemd worker against malformed and expansion-bomb fixtures.
2. Safe attachment ID ownership, lifecycle, profile binding, no payload logs, no public staging.
3. General reverse provider plus actual attachment upload through narrow profile-bound broker; verify genuine provider results, timeout/rate limits, no redirects and fail-closed paths.
4. Real SearXNG result normalization, structured source provenance, bounded targeted C005 fetching and evaluation on real heterogeneous sources.
5. One JSON search_web interface in C008, explicit profile identifiers; no standalone extra model or public root interface.
6. Revision-safe coexistence with accepted C005, operator apply/rollback/verify and actual guest acceptance.

Candidate CI uses distribution parser packages only for fixtures; this is not a production dependency lock.
