# Roadmap and acceptance gates

- [x] C000: record agreed architecture, scope, tool contracts, research leads and preflight; repository baseline only.
- [x] C001: operator selected and provisioned host/VM; guest Debian/Docker/QGA, resources, DNS, overlay reachability, package health and Docker/Compose smoke verified. [Acceptance](acceptance/C001.md). Host-level capacity, power and backup readiness remain operator-owned; no inference or memory reconfiguration.
- [x] C002: pinned SearXNG, live Compose, HTML/JSON, independent read-only Sentinel smoke, restart and stop/recreate passed. [Acceptance](acceptance/C002.md). Bing/Brave, native DDG and Wikimedia accepted; Google unresolved and explicitly deferred (C002G).
- [ ] C003: family UI, Caddy ACL/TLS, preferences, ranking, browser setup, category quality and AI rate budgets; test independent users. [Prepared implementation](c003-ingress.md); VM and edge acceptance pending. Image proxy activation gated on C004/C005 verified destination policy.
- [ ] C004: Multi-NIC namespaces, private egress/DNS, Tor SOCKS and onion capability. Verify packet captures with controlled test traffic, IPv4/IPv6, DNS, tunnel down, route withdrawal, Tor down, reboot/Docker restart; no fallback. Evaluate onion index and circuit isolation; record failures.
- [ ] C005: HTTP extraction and browser fallback, adblock enabled, SSRF protections, profile-bound access, limits and queue. Test static docs, JS, ads, redirects, rebinding, subresources, decompression, resource pressure, Tor/onion rendering.
- [ ] C006: reverse image retrieval for URL AND authorized attachment; TinEye baseline, general visual adapters, art/anime candidates; test exact, resized/cropped, unrelated and ambiguous samples, metadata stripping, provider failures and no public temporary hosting or cross-profile upload. Provider availability/terms must be validated; no mandatory paid API.
- [ ] C007: deterministic Quick Lookup; corpus of multilingual terms, new entities, ambiguous names, stale facts and contradictions; measure latency and output size, verify no additional LLM.
- [ ] C008: Open WebUI integration, three tools, schema/version and attachment bridge, result ID inheritance; disable duplicate model-facing native tools, enforce memory isolation and auth. Verify integration on actual installed version.
- [ ] C009: full acceptance: privacy/SSRF, stability, concurrent family/AI search, rate limits, quality, CPU/RAM/PSI/disk, backup/restore, upgrades and rollback. Document residual limitations.
- [ ] C010: final runbooks, endpoints (sanitized public docs; private operational inventory outside Git), version lock and handoff.

Order can be adjusted when dependencies justify it; no passing gate without evidence. Tor and reverse image features are in scope even when experimental; if an external provider cannot meet the requirements, record limitation rather than claim success.
