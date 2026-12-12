# C003–C008 exact release gate

Each ordinary workflow has its own file triggers. That can leave a new HEAD without an exact-pin result for an unchanged layer. This explicit gate reuses the six existing CI workflows in parallel on a single revision: Offline, Evidence (real isolated systemd/TLS), Quality (pinned SearXNG), Native Open WebUI schema/build, Chromium UI and fallback Yuki toolkit. It requires all six to succeed before the final result job. No deployment credentials, environment or guest access. Changes to this note on the product branch trigger the gate; normal feature development can keep narrower path-based triggers. For every intended deployment candidate, require the full gate on the exact commit, not a combination of older runs. C009/C010 remain outside this gate.

## First run

Requested after the combined internal thumbnail runtime and Gateway dispatcher, fixed-public trial, and updated native smoke. The native image proxy HTTP route is still disabled. Native registry updater integration, live Search migration, CSE/Lens observations, authenticated live browser, external router acceptance and full thumbnail transport remain pending. A green gate establishes CI evidence only.

## Second run: migration recovery and Core readiness

The first exact gate at `439dc8f48e365cf3edab6f3bee053ca5a2f91f7e` passed all six layers and result ([run 48879724597](https://github.com/kotaru34/tethys-search/actions/runs/48879724597)). Follow-up changes: interrupted-apply recovery and socket inventory, actual isolated raster worker and internal broker fixture, existing-client Core smoke without credential export or registry changes, per-engine thumbnail coverage and before/after CSE receipt. Evidence for the isolated worker/broker at `182f14a4` passed 392 Python tests, 8 isolated jobs, 4 thumbnail broker checks, 15 family TLS checks. Native at `c7edb0db` passed 22 tests and actual v0.13.4 schema conversion (one function, 18 fields). Intermediate Evidence failures at `a95e1cef` and `c7edb0db` were caused by importing the standalone diagnostic's test-path setup; corrected at `9c14d1e2`. Require this second exact gate before using the new package. No production mutation or live provider acceptance.

## C006/C007 narrow migration gate

Algorithm-only release 165e5501b2ca6c5bd2bbf4c47c3aa1871ba8e74d passed all six workflows and final result ([48906473438](https://github.com/kotaru34/tethys-search/actions/runs/48906473438)). The new revision-only migration, its pure manifest transition and operator tests require a new exact gate. No production mutation. See [quality batch](c006-c007-quality-batch.md).

## C009/C010 acceptance package

Run the same exact six-layer CI on the acceptance checkout. This verifies regression tests, not the live C009 gates. The acceptance-only commit is not a runtime upgrade. See [C009/C010](c009-c010-acceptance.md).

The independent Core registry reader is covered by real disposable SQLite tests in Offline, not a live registry check. Re-run the exact gate after this addition.

Extended C009 workload/recovery candidate requires fresh exact gate; pure tests cover resource stop, exact budget/cache evidence and real temporary staged byte rollback/forward. No live workload or independent backup restore established by CI.

C004 current profile review candidate: pure route, scoped nft inventory/counter normalization, search/onion evidence and phase classifier tests. Exact acceptance CI required; no live profile, external router or packet acceptance in CI.

C004 diagnostic follow-up: exact gate covers closed reason classification, subprocess failure vs network failure, IP validation, SOCKS/TLS distinction and RFC control semantics. No live evidence until operator runs it.

Versioned Python path matching corrected to use a literal dot; require the full gate on the corrected commit.

C004 live baseline at 378dc7e succeeded, but exact CI 48911390995 Evidence failed on a test fixture AttributeError (__enter__ missing on Mock, 427 tests, one error). Use MagicMock for the RFC response context manager; this is a test-only fix. Re-run all six layers on the new exact acceptance commit. No production code change.

C004 router mechanism regression is separate CI (c004-router-xfrm.yml), with actual isolated XFRM and nftables, not actual router failure. Review both exact product gate and dedicated fixture before any new admission design. No production change.

Restricted C004 profile search backend is an unconnected candidate. Exact CI exercises the closed contract, profile binding, no fallback, bounded transport and failure/drift. No deployed admission, actual private payload or router outage claim.

Restricted gateway/native 0.6.0 candidate: require exact six-layer product CI and separate local migration acceptance before any profile admission. Previous b1920ea product gate 48913111613 passed.

Profile migration candidate includes offline transition/rollback and revised client smoke. Exact release gate must pass before applying. 09d23f8 evidence/toolkit failures were investigated and corrected.

Core profile smoke mode adds dedicated profile checks to the existing native product-check path, retaining legacy Standard regression. Migration now validates both authenticated bridge roles. Require exact release gate before operator apply.

C004 quality candidate: first-word noise guard, English/German/Ukrainian regressions and diagnostic-only Bing selection. Exact release gate required before live quality comparison.

C004 lookup candidate: native 0.6.1, profile-safe validation errors, profile lookup broker/gateway/client and science snippet regressions. Exact gate required; C005 source pin unchanged.

Combined profile quality migration: exact source/manifest transition preserves prior seal and C005, one benign Bing comparison, Private/Tor lookup guest checks and native 0.6.1 profile smoke; require this exact release gate before apply.

Profile parity server candidate includes existing Bing Images/Ahmia inventory plus expanded video/package pool renderer and regression tests. Exact CI required; no worker settings applied.

Profile parity native 0.7.0 shares the server capability catalog. Quality CI boots both expanded C004 profiles on the exact image with no external network; native and backend tests cover category/scope/provenance.

Parity CI correction: Private real isolated boot + both exact upstream config merges; Tor live proxy check explicitly deferred to guest startup. Include shared capability module in shell toolkit package.

C005 profile fetch candidate: independent operator pin 22a2722297d217e359d5c0bf0f396f83f0558fe7, protected runtime source parity, explicit separate fetch admission, same-profile result projection and cache isolation regressions. Requires coordinated migration and guest verification.

C005 fetch migration candidate: prior five layers passed, evidence contract corrected; independent pin and exact receipt transition, rollback and guest smoke gates. Native profile smoke covers image and retrieval, with v2 rejection. Require exact release gate before applying.

C005 revised onion acceptance: prior exact CI passed and live RFC retrieval succeeded in both profiles, root onion HTTP 200 but no text. Distinguish origin/HTTP observation from content evidence; require actual content from Tor home auto or official Debian page. Tests cover empty HTTP 200, wrong origin/profile/marker and access interstitial. Exact release gate before retry.

Core smoke revision records accepted live db0ed9f fetch/Ahmia receipt, replaces failed Debian fixture with successful Tor Project auto extraction, requires Ahmia v3 result provenance, and distinguishes media-provider review. Generated native source unchanged. Exact release gate required for this test revision.

C004 expanded worker lifecycle candidate adds Commons to both image pools, existing seven video/package engines, private isolated pinned-image boot and both upstream merge fixtures, pure rebind/rollback and stable network comparisons. Guest service restart and provider observation remain necessary.

C007 document lookup 0.7.1 candidate: exact accepted C004 9a1c4305 worker receipt/journal reconstruct gateway baseline; verify worker settings, fixed installed runtime, scoped network, C005 pin and existing seal. Revision-only activation and exact rollback; two actual same-profile FreeBSD document lookup probes (local Private / TLS Tor), require real document excerpts and provenance. Core smoke adds document lookup; native registry version metadata follows 0.7.1, no extra registry work requested. Exact release gate pending. Reverse image profile support not yet implemented.

C007 document enrichment also bounds canonical URL parsing failures and rejects queries without extractive-ranking terms before network work, preventing an unusable source from aborting the operator.

C006 initial profile transport candidate: same-profile fixed provider request and raster acquisition using existing C005 Transport; fixture POST, proxy envelope and mismatched profile tests. Gateway and root admission remain Standard-only. PDF is excluded from profile parity.

C006 transport follow-up: bind Tor worker envelope to exact C004 transit SOCKS address; update Lens fixture to specify Standard transport identity. First candidate quality job 150472452136 failed because the prior fixture omitted that identity. Exact CI required again.

C006 scoped operator transport candidate: explicit visual_profiles subset, C005 per-profile UID and namespace, worker verifies actual namespace inode before connection, current seal checked around each transaction, cleanup and Standard core invariants. Root helper is not yet dispatched by the gateway. Synthetic runtime and envelope tests; actual namespace/provider acceptance pending.

C006 gateway candidate: explicit configured visual profile admission, selected-profile image attachment and URL grants, root operator dispatch with pre/post seal and namespace worker, same-profile projection, attachment cleanup and provider boundary fixtures. Existing deployed config lacks visual_profiles, so profile visual calls remain blocked until migration. PDF attachment handling remains unchanged.

C006 native profile visual candidate 0.8.0: existing remote consent methods receive selected profile for add/grant/remove and URL grants, native and harness forward reverse_image through the existing function, client rejects cross-profile results; image cache already includes profile. PDF behavior unchanged. Current Search production 8f3f788. Migration and live provider acceptance still pending.

C006 0.8.0 activation candidate: revision-only migration from accepted C007 8f3f788, retains C004 settings, C005 pin, seal and ingress, extends root-owned admission to visual_profiles. Runs six fixed public URL visual trials (three already admitted providers, each profile once) through local Private and real TLS Tor; validates profile/provenance and requires actual provider response evidence per profile, reports content separately and rolls back on contract/runtime gate failure. Separate image attachment vault lifecycle checks; actual attached-image upload not yet observed live in these profiles. All six CI layers passed at c19b31f5 before native/activation additions. Exact candidate CI required before apply.

C006 follow-up operator-only candidate retains production 5320c38d. Mocked attachment acquisition/consent/execute/cleanup fixtures exercise success, source denial, provider refusal, and cleanup on exception. Exact release gate applies to the follow-up revision; no new native artifact import required for this script.

C004 onion diagnostic candidate: fixtures distinguish upstream empty JSON, normalization loss, ordinary form/token redirect and explicit noResults marker; no production changes. Live evidence required to determine cause.
