# C002W — Wikipedia repair and browser comparison

## C002P operator evidence (2026-12-05 22:05:58 UTC)

Operator supplied sanitized receipt from revision 71147132eb0f51b16e55b7d9c46f38d7ba135cec. Offline tests passed. DDGS 9.16.1 wheel hash verified; dependency versions included primp 2.0.2 and lxml 6.2.1. Google backend not registered; explicit DDG backend selected Duckduckgo but returned DDGSException/no results in 254 ms. Neither was run in the container namespace after failure. Native Google forbidden (619 ms), DDG CAPTCHA (133 ms), DDG web zero matching results (176 ms), Wikipedia not loaded. Guest and container DNS availability and HTTPS root status matched for each tested host. This does not establish query endpoint availability or identical public egress. This receipt was supplied by the operator, not independently retrieved in this turn.

Related upstream report: https://github.com/deedy5/ddgs/issues/498 (not proof of identical root cause).

## Candidate

Apply a minimal Wikipedia-only config migration using the documented MediaWiki Action API module, locale-specific base URL, text search and descriptive useragent suffix. The upstream module supports these settings: https://docs.searxng.org/dev/engines/mediawiki.html and https://docs.searxng.org/admin/settings/settings_outgoing.html. Existing native Google and DDG settings unchanged. Do not apply the earlier five-provider quality migration. Require real Wikipedia provenance and matching Wikimedia host in English and German; verify general search and unchanged secret/pinned image/loopback listener. Restore old settings if migration tests fail.

In the same operator command, compare one ordinary fixed public search per provider in actual Debian Chromium. Install Debian chromium and chromium-sandbox if absent; this anticipates the approved later browser engine, adds no daemon, and may consume disk. Disposable nonroot profile, default sandbox, no copied cookies, proxy, stealth, fingerprint spoofing, challenge solving or repeated attempts. Count only known result markup, report challenges separately. Browser parser is deliberately conservative and can undercount changed or delayed markup; no-results is not proof the browser was denied. No browser result is yet integrated into SearXNG. A working browser test is diagnostic evidence, not provider acceptance or authorization to evade access controls.

Operator runs revision-pinned scripts/wiki_repair.py apply. Receipt /var/lib/tethys-search/acceptance/C002W.json. Agent runs scripts/wiki_repair.py verify unprivileged to check Wikipedia separately. Browser-package failure is reported separately from Wikipedia migration. Google/DDG full C002Q acceptance remains pending regardless of outcome. Added five offline tests; run all before applying. No private routes, Caddy, SSH/Sentinel, PVE or inference changes. No permanent external Python dependency introduced. 
