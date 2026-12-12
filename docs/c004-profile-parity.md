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
