# C002G — ten-route Google investigation

Research and source review 2026-12-06. See google-candidates.json for distinct candidates and sources. These are ten implementation/access routes, not ten proven independent Google indexes or ten working live fixes.

1. Native: #6892 merged Nov 17 (cf3c20177b661d37c1b20562944861c962e8261a), exact google.py blob afa863a4f9a7e5ae680a0e76e39df228a24d1a56 is already present in both December pins. Current image has not had a targeted Google probe after promotion. Test ordinary existing engine once; only on success test second language/query. No header/identity changes, retries after refusal, or alternate exit. This is a new-image acceptance check, not a bypass.
2. DDGS: exact latest source 8e74959141106702645020dcb853c6453b5e5195 disables Google. Prior VM C002P confirms missing registered backend; auto is not Google. No reinstall.
3. Googler: archived, exact commit f55837974ae0566acd8125f59f5948be20e03b41. Existing upstream tests make real network calls, so use actual parser against local sanitized modern fixture instead.
4. googlesearch-python: fbb1f3a935f96d87da99f587da977ebe2c8883ae. Run its real parser with mocked transport and synthetic positive and modern sanitized fixture/challenge. Do not use its cookie/UA request machinery.
5. OpenSERP: 0f9eefd2691b47e5e77a8251aa8256b36ce869b2. Actual Go ParseHTML unit tests, no browser or upstream live searches. Separate fixture results from access success; upstream config includes anti-bot features not used in this audit.
6. Whoogle: archived, maintainer announced end of life July 24 2026. No viable live reinstall. Mullvad Leta also shut down Nov 27 2025.
7. Startpage: licensed partner results from Google and Bing; pinned upstream settings mark adapter inactive. Do not activate inactive challenge-related code. Not a native Google result.
8. Ecosia: Google/Bing/EUSP partnerships; no native engine in pinned settings. A separate service, not native Google provenance. No approved programmatic integration yet.
9. Official Custom Search JSON API: closed to new customers, transition deadline Jan 1 2027; no operator-owned approved credential. SearXNG Google CSE is not evidence of this API credential; no public/shared key or third-party CSE identifier used.
10. Google Full Web Search: official overview offers contact form; no partner access or public stable API available. No guessed endpoints.

Other paid SERP services and Gemini grounding reviewed but excluded as mandatory dependencies: no provider agreement or budget authorized, and Gemini introduces another LLM. No public instances used as relays. No new third-party dependencies on production VM.

Operator command: scripts/google_matrix.py apply at exact approved revision. Existing C002U receipt/pin/settings, Docker mapping, native source Git blob and offline suite verified first. Test three accepted independent controls (Bing, DDG, Brave), then one ordinary isolated Google query; on success only, second distinct query. Report ten rows, with unsupported/untested explicitly marked, no source substitution. Production container/config untouched, no restart. Receipt /var/lib/tethys-search/acceptance/C002G.json; verify reads receipt without sudo. A failed gate does not imply other candidates were executed. External parser workflow is separate on GitHub Actions; it checks actual parser code and fixtures, not VM egress or live Google. If direct access still denied, record unresolved rather than claiming ten successful fixes.

References: docs/google-candidates.json; https://github.com/searxng/searxng/issues/6835 ; https://github.com/searxng/searxng/issues/6570 ; https://github.com/searxng/searxng/issues/6359 ; https://mullvad.net/en/blog/shutting-down-our-search-proxy-leta ; https://developers.google.com/search/docs/essentials/spam-policies .
