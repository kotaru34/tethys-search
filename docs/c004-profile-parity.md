# Profile category parity candidate

The previous lookup/quality migration at 9f3793c has successful exact
offline and product release CI (48917273961, 48917273997); it has not
been deployed. Current accepted production remains 1239113d / native 0.6.0.

The original C004 keep-only inventory already contains Bing Images in
both profiles and Ahmia only in Tor. The candidate now compiles image,
video, packages and explicit Tor onion search in addition to prior text
categories. Image rows carry validated original image URLs; video rows
use the existing indexed-video metadata and scope semantics; packages
use native npm/crates.io/Docker Hub/Packagist. Onion result normalization
requires valid v3 onion URLs and Ahmia provenance; clearnet and onion
categories remain distinct. Quick Lookup supports packages as text.
Media categories are search operations rather than extractive lookup.

Pinned source reviewed:
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/settings.yml
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/bing_images.py
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/bing_videos.py
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/sepiasearch.py
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/ahmia.py

The pinned Bing media adapters use their distinct async search endpoints;
SepiaSearch uses its public PeerTube search API; Ahmia uses the upstream
onion endpoint and its ordinary form token. No live provider reachability
or quality claim is made. Expanded engine settings retain the existing
outgoing block and add the seven missing engines with explicit enabled
settings. The existing root transport checks expanded pool membership
before initiating a request. Candidate settings must be boot-tested, then
installed through a separate scoped C004 lifecycle with a fresh local seal.
C005 fetch and native adapter parity remain subsequent work.

Native 0.7.0 now includes the shared category catalog in its generated single-file artifact. The exact product quality CI adds isolated boot of both expanded worker settings; actual worker installation and C005 fetch admission remain separate. Use the already-green 9f3793c for the pending quality/lookup migration, not this parity candidate.

CI correction: 431a7d6 quality job 150450489704 observed actual Private startup (17 engines, 7 new enabled). Tor startup in the network-none fixture exited before readiness. Pinned upstream [network.py](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/network/network.py) verifies the proxy against check.torproject.org when using_tor_proxy is true. Preserve this guard, validate Tor's exact merged configuration offline, and require a real guest startup. Shell toolkit installer now bundles profile_catalog.py. No successful Tor startup inferred.

Live 0.6.1 migration accepted at 9f3793c (15/15 checks). Onion discovery requires explicit Tor/onion category. Native candidate reports obsolete_onion_v2 before network access and onion_requires_tor for non-Tor v3 requests. The production Tor fetch gate still requires its own transition. Fixed optional Private using_tor_proxy test key after CI 48918524428.

## Worker lifecycle candidate after live fetch

Operator accepted native 0.7.0 formatting: registry 9d06e23 reported valid syntax, same AST, active tool, matching version and stored spec. No further registry work requested. Current Search db0ed9f. Candidate expands both C004 worker settings with the seven previously reviewed video/package engines plus wikicommons.images; image pool Bing + Commons. Wikimedia upstream source uses unauthenticated MediaWiki API; Openverse upstream notes poor availability and is deferred. New operator migration verifies accepted fetch receipt, preserves settings outside both C004 workers, stops/restarts the existing C004 supervisor locally, compares scoped nft/routes/address semantics and runtime hashes, verifies exits and actual /config membership, then rebinds the gateway seal with unchanged C005 pin. Six bounded provider probes are reported independently of provider availability; exact release CI and live worker migration pending. Rollback restores old settings and source with a fresh seal, since worker identities change. No further Core import needed for this server-only package.
Pinned upstream source: https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/wikicommons.py (MediaWiki query API with imageinfo original URL and description URL); https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/openverse.py (unauthenticated JSON API but explicit September 2026 availability warning). New candidate uses 18 Private and 19 Tor engines. Actual provider availability is not yet established. Apply via scripts/c004_profile_workers_migrate.py after exact CI succeeds. This restarts only C004's existing supervisor, temporarily pauses authenticated gateway sockets, and renews the profile seal. The C004 restart itself requires operator approval through execution of the pinned apply command. A real external router outage remains outside the test scope.

## Live expanded worker acceptance

Live 9a1c4305 C004ProfileWorkers accepted: 14/14 checks; 18 Private and 19 Tor engines, all eight additions enabled. Both image pools returned Bing and Commons; both video pools returned SepiaSearch and YouTube; both package pools returned all four indexes. All six queries had content, no engine failures, 4.609–5.428s. Standard/Private/Tor exits matched expected classifications; network preserved, fresh seal accepted. Search production 9a1c4305. Native 0.7.0 already registered. New 0.7.1 candidate adds same-profile document-enriched lookup using existing C005 fetch admission and shared deterministic passage ranking. Up to two documents, bounded time, distinct preview/document provenance and explicit failed fetch counts. Exact CI and migration pending; reverse-image profile transport remains separate.
