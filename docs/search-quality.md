# C002Q — general search quality repair

Status: candidate, not applied. Date: 2026-12-05. C002 remains accepted; this is a prerequisite to opening family ingress in C003.

## Live findings

Read-only probes via the authorized target, fixed public queries only; no raw result bodies or private network data retained.

- Google: forbidden. DuckDuckGo: CAPTCHA. Qwant: forbidden. Yep: HTTP error. Do not retry these repeatedly, bypass challenges, rotate exits to evade an origin restriction, or hide provider errors.
- Wikipedia and Wikidata were absent from the actual /config engine inventory. Explicit selection of each fell back to 20 other-engine results (zero matching provenance), not Wikipedia/Wikidata. Direct Wikipedia Action API returned HTTP 200 and 3 results; summary endpoint returned HTTP 200 and a nonempty summary. This establishes reachability, not the exact reason the default adapter did not initialize.
- Bing (10), Brave (26), Yahoo (7), Mwmbl (91) returned matching-provenance results for Debian security updates without errors; these four also passed an earlier fixed public query. All four were disabled by default.
- Google CSE was enabled by upstream defaults. Its upstream adapter is not the official keyed JSON API and currently references a third-party CSE identifier; do not make it the mandatory search dependency. Google's official Custom Search JSON API is closed to new customers and existing users must transition by 2027-01-01. No new paid service or credential assumed.
- Upstream Wikipedia summary adapter can emit infobox-only results, so an empty result list by itself is not a valid general Wikipedia health test. Here the actual adapter was missing and no infobox was returned.

## Candidate

Keep C002 image, container resources, loopback listener, secret, and other deployment settings unchanged. Enable verified general providers explicitly: Bing, Brave, Yahoo, Mwmbl; give Bing/Brave highest weights, Yahoo and Mwmbl lower weights (Yahoo is not counted as independent from Bing). Configure the same Wikipedia engine name using upstream MediaWiki module, full-text Action API, locale-aware base URL. Disable default general queries to blocked providers and unverified Google CSE, and make specialized currency/translation engines opt-in. Other upstream categories remain unchanged. No promise of perfect upstream availability. Google and DuckDuckGo remain available for explicit user selection where supported, but have not been repaired or accepted; re-evaluate after provider cooldown or via an authorized service/API. Wikidata is not yet fixed; scope its structured lookup separately at C007. No cross-profile fallback.

The candidate is in deploy/searxng/settings.quality.yml.example. C002 settings.yml.example remains the accepted rollback baseline. Future C003 configuration must build on the accepted C002Q candidate rather than re-running C002 bootstrap.

## Operator apply and acceptance

Run the exact revision-pinned command provided by the agent, invoking scripts/search_quality.py apply. The runner checks correct target, clean checkout, all offline tests, existing pinned image/memory/ports, exact known baseline or candidate bytes. It atomically replaces only the known settings file and restarts the core. It tests the exact effective general engine set, all five configured providers individually (Wikipedia provenance and wikipedia.org host required), three aggregate queries (English and German; official source checks on known technical queries), two of Bing/Brave/Mwmbl independently represented, zero reported upstream errors on the tested queries, restart persistence and unchanged secret. If a changed configuration fails, it restores the prior bytes, restarts and checks readiness; a rollback failure is explicitly recorded. No data/volume deletion. If settings were already the candidate, failure is reported without replacing existing settings. No changes to router, Caddy, SSH or Sentinel.

Root-owned sanitized receipt: /var/lib/tethys-search/acceptance/C002Q.json. Use scripts/search_quality.py verify over existing scoped Sentinel authority without sudo, while checkout remains at the applied revision. It verifies receipt, actual enabled engines, loopback probes, Wikipedia and a fresh general search. Do not mark C002Q accepted before live evidence. Tests are acceptance samples, not a proof of future search quality or full multilingual coverage.

## References

- https://docs.searxng.org/admin/settings/settings
- https://docs.searxng.org/admin/settings/settings_engines.html
- https://docs.searxng.org/admin/settings/settings_search.html
- https://docs.searxng.org/dev/engines/mediawiki.html
- https://docs.searxng.org/user/configured_engines.html
- https://github.com/searxng/searxng/blob/master/searx/engines/google_cse.py
- https://developers.google.com/custom-search/v1/overview

Official documentation checked 2026-12-05; actual candidate compatibility with the pinned image is a live acceptance gate.
