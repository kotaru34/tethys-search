# Google and DuckDuckGo recovery — C002Q remaining scope

Date: 2026-12-06. Keep accepted Wikimedia configuration at C002WD. Do not apply older quality templates or replace blocked engines with falsely attributed results.

## Verified evidence

- Native Google search returned forbidden/access denied, and ordinary headless Chromium on the guest encountered a Google challenge. Root HTTPS URL succeeded; this does not establish access to search URLs.
- Native DDG HTML returned CAPTCHA even with an explicit English locale. DDG Web returned zero matching results without an error, and explicit DDGS 9.16.1 Duckduckgo class returned no results. DDGS Google backend was absent.
- DNS and root HTTPS results matched between guest and existing container. User reports working normal browser and DDGS CLI on laptop on same LAN; identical public egress, browser state and explicitly selected DDGS backend are not proven by that observation.
- Pinned SearXNG e734a72f5 google.py requests the search page and parses provider-specific result markup. HTTP errors may occur before parser execution; the pinned network error mapping classifies HTTP 402/403 as access denied. Do not infer the exact HTTP status from a coarse class alone.
- Pinned duckduckgo.py uses HTML search and identifies a provider challenge form; first-page CAPTCHA does not demonstrate a pagination-token defect. Pinned duckduckgo_web.py has a separate bootstrap and result parsing flow, and logs absence of its expected first-page script link. Missing results alone do not prove which stage failed. This adapter also contains challenge-handling logic; do not extend or use that as a means to evade restrictions.
- Upstream issue #6835 reproduces browser-success/server-403 from a home network. #6986 reports persistent DDG CAPTCHA. #6931 was closed by #6946 in November and the corresponding engine change is already present in e734a72f5. Do not blindly reapply it. #6779 reports a locale-specific issue but our English tests also failed.

## Recovery plan, in order

1. Preserve the active C002WD config and existing service. Gather bounded classifications from local /stats/errors and retained Docker logs (not raw traces or request parameters); identify the specific failure stage and HTTP status where the retained evidence permits. No new upstream search queries in this audit.
2. Compare operator's ordinary interactive browser using the same intended standard egress; check that client and server actually use the same exit. If a normal provider-supported human verification is offered, the operator can complete it manually in that browser, without transferring cookies or credentials into the service. See official SearXNG documentation. Never automate challenge solving, rotate exits to evade an origin restriction, spoof client identity to defeat it, or repeatedly send rejected requests.
3. Review upstream releases and fixes against the exact pinned revision. For genuine protocol/parsing defects, test reviewed changes in fixtures and a disposable pinned candidate, preserving result provenance, limits and rollback. If access is restored by the provider, run one isolated native first-page query per engine, then a second distinct query only on success. Compare result provenance and known official domains; do not treat successful aggregate search or DDGS auto as Google/DDG success.
4. If direct programmatic access remains denied, request supported access or review authorized provider search offerings, cost and coverage before any integration. Google Custom Search JSON API is closed to new customers and scheduled to discontinue 2027-01-01. DuckDuckGo Instant Answers is not a full organic search API. No mandatory paid dependency or third-party search provider substituted without operator approval. If there is no supported free full-search route, report that constraint explicitly instead of promising unconditional access.
5. Keep C002Q open until both named engines return genuine results, or the operator explicitly changes the requirements. Check Wikimedia regressions, aggregate quality, latency and independent Sentinel verification. Do not open C003 ingress as a shortcut.

## References

- https://github.com/searxng/searxng/blob/e734a72f5/searx/engines/google.py
- https://github.com/searxng/searxng/blob/e734a72f5/searx/engines/duckduckgo.py
- https://github.com/searxng/searxng/blob/e734a72f5/searx/engines/duckduckgo_web.py
- https://github.com/searxng/searxng/blob/e734a72f5/searx/network/raise_for_httperror.py
- https://github.com/searxng/searxng/issues/6835
- https://github.com/searxng/searxng/issues/6986
- https://github.com/searxng/searxng/issues/6931
- https://github.com/searxng/searxng/issues/6779
- https://docs.searxng.org/admin/answer-captcha.html
- https://developers.google.com/custom-search/v1/overview

Sources inspected 2026-12-06. Provider-internal risk scores are not observable; do not claim a precise hidden classification rule or a guaranteed repair.
