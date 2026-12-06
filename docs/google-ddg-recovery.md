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


## C002A live operator audit — 2026-12-06

Revision 9b2c24a174aed10ab37ef1f3e354684de9b030e7, supplied by operator. 45 offline tests passed. C002WD settings digest and core identity verified unchanged. No new upstream search queries. Inventory: Google and DDG Web registered but disabled by upstream defaults; DDG HTML registered/enabled; Wikipedia and Wikidata registered/enabled. Retained provider logs: Google two HTTP 403 observations and two access-denied/suspended observations; DDG HTML nine CAPTCHA/suspended log lines; DDG Web one HTTP 202 and one missing-first-page-link log line. Local metrics contain zero contexts for these engines after prior restarts. Counts are log observations, not independent request counts; the retained logs do not establish which internal origin risk signal triggered a rejection. DDG Web 202 and missing bootstrap resource are evidence of the upstream response not matching its expected success contract, not proof of an HTML parser defect.

Compared upstream master to pinned e734a72f5 on 2026-12-06 using GitHub blob identifiers:
- google.py identical (afa863a4f9a7e5ae680a0e76e39df228a24d1a56).
- duckduckgo_web.py identical (437b975431424706b723d0711128fc96900d95f3).
- duckduckgo.py changed (pinned 752341c2ff78d89134e44d57363b779ef735d3a2, master 947a02936ce5cf340c39cccdb8bc0cf975a828a6); differences concern header construction. No verified fix for this deployment. Do not upgrade the production image solely on this evidence. Upstream #6835 and #6986 remain open as of this date.

### Next decision gate

No more repeated automated search probes against the rejected providers until there is new evidence of restored access or a reviewed applicable provider-compatible fix. First compare the actual public IPv4 egress from the guest with the operator's ordinary laptop browser using the same IP-check endpoint; only report whether they match, not the IP itself. If different, diagnose the intended standard routing separately (do not change exits to evade an origin restriction). If the same, use the normal browser on that connection to confirm a public test query and any provider-offered interactive verification, then check whether the provider permits automated access. Human browser success alone does not establish that automated access is permitted or will succeed. Only then perform bounded isolated native first-page tests as documented above. If access remains denied, require a supported provider API/arrangement or an explicit operator decision about scope, rather than more speculative configuration changes. Google full web search access inquiry is linked by the official Custom Search API overview; no new public signup for the retiring JSON API. No verified full organic DDG API or provider-supported replacement has been identified. No changes to working Wikimedia or other providers in this audit.


## Standard IPv4 egress comparison — 2026-12-06

Operator supplied guest curl output and laptop browser screenshot from the same IP-check service. Public IPv4 values match exactly; do not retain the address in this public repository. This rules out a different IPv4 exit for those specific probes, not a difference in IPv6, per-destination routing or individual HTTP sessions. Combined with the operator's reported normal-browser search success and native/headless failures, an IP-only blanket denial is not a sufficient explanation. The precise upstream risk criterion remains unknown.

The earlier successful DDGS CLI invocation is a useful diagnostic lead but its exact version, backend selection and output are not available in the retrieved evidence. Obtain the actual earlier command/version (without private search content); auto backend success is not DuckDuckGo acceptance. Do not repeat rejected requests without new evidence. No network or provider configuration change justified by the IPv4 comparison alone.

Supported access references checked 2026-12-06: Google explicitly describes unauthorized automated Search queries as machine-generated traffic in https://developers.google.com/search/docs/essentials/spam-policies ; the Custom Search JSON API is closed to new customers and existing users must transition by 2027-01-01, with a full-web-search inquiry option at https://developers.google.com/custom-search/v1/overview . DuckDuckGo offers integration inquiries at https://duckduckgo.com/duckduckgo-help-pages/company/partnerships ; this is not confirmation of a free organic results API. A supported provider arrangement must be evaluated against the no-mandatory-paid-API project constraint before integration. Keep C002Q open and preserve working Wikimedia.

## C002U outcome — 2026-12-06

Native DDG is repaired by the official upstream PR #7027 release, with two canary queries (10 results each, 647/610 ms) and one production query (10 results, 698 ms), no errors or foreign provenance. No alternate exit or custom adapter. The DDG Web variant was not retested. Google adapter unchanged, issue #6835 remains open; Google not tested by this rollout. Do not apply obsolete DDG recovery steps above. See [accepted operator evidence](acceptance/C002U.md).
