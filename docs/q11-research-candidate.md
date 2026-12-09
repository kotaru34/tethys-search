# Q11 research and candidate — 2026-12-09

Code revision c7288aba525bf87babf681cfd1ab96fcdb71c24a. Separate from the C008Y client pin and existing
Q10 deployment. No live provider/production change in this batch.

## Category research

The exact SearXNG pin 8db8dcca1d56edcc537a5094384b6d32fa264ae4 was
inspected: settings.yml and engines arxiv, crossref, pubmed,
semantic_scholar, openalex, pypi, npm, crates, docker_hub, hackernews,
google_news, duckduckgo_extra and bing_news. See:
https://github.com/searxng/searxng/tree/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines

- Science: arXiv and Crossref official APIs, PubMed E-utilities
  (two-stage search/fetch). Semantic Scholar's pinned adapter uses
  unofficial web API. OpenAlex changed account/key policy during 2026;
  current help says basic keyless queries allowed, while older 2026
  announcements required keys. Treat as optional test, no personal
  account or key. https://help.openalex.org/api/authentication/
  and https://blog.openalex.org/openalex-api-new-features-and-usage-based-pricing/
- News: existing DDG News and Bing News independently tested; Google
  News adapter uses ordinary Google helper, shared refusal risk, so
  opt-in only. Wikinews supplemental. CSE web is not a news index.
- Packages: crates.io and Docker Hub search APIs; pinned npm adapter
  actually uses third-party npms.io, not the npm registry API.
  PyPI adapter scrapes HTML /search (potential challenge); opt-in.
  Packagist API optional. Test exact ecosystem matches, not download
  or install packages.
- Community: HN Algolia API and Stack Overflow; Lobsters optional.
  No native Reddit engine found in the pinned whitelist/settings;
  test CSE+DDG site:reddit.com as web references, not verified
  Reddit API. Do not broaden all default Standard/Tech requests.
- Practical operator reference: https://github.com/mycelibre/utilibre/blob/main/docs/searxng-engine-review.md
  and current upstream https://docs.searxng.org/user/configured_engines.html .
  Actual provider health still must be measured from our egress.

Implemented src/tethys_quality/extended.py with isolated category pools,
small budgets, fixed EN/DE/UK queries, explicit provenance, cooldown
exclusion, source navigation targets, optional providers and site-scoped
Reddit discovery. Candidate retains Q10 Standard and video defaults
(YouTube+SepiaSearch). New tabs and engines are not enabled in the
accepted production config, nor advertised to the current Yuki client.
CI validates actual pinned-image startup, including the extended native
category memberships, without external queries. No new runtime daemon.

## Lens follow-up

Prior live receipt reached consent HTTP 200 and rejected the schema.
The exact failed check was not retained. Additional research:
https://github.com/cavi-au/Consent-O-Matic/issues/25,
https://github.com/uBlockOrigin/uAssets/blob/master/filters/annoyances-cookies.txt
and https://github.com/uBlockOrigin/uAssets/discussions/18598 show
normal visible reject-all control automation, not a supported Lens API.
https://github.com/searxng/searxng/issues/6171 documents the value of
diagnostics when successful HTTP responses contain no parsed result.
No static/shared consent cookies or access-control evasion adopted.

Lens parser now counts POST/save forms, unsupported/duplicate controls,
missing/invalid/mismatched continuations, recognized reject buttons
and eligible submissions. Only fixed count fields and outcome enums
survive the operator receipt. No form values, URLs, session identifiers,
cookie names/values or raw HTML. Ignore irrelevant invalid forms rather
than abort valid later form. Allow semantically equal continuation
query encoding/order only; exact host/path and query values/multiplicity
must still match. No new GET save flow, challenge bypass, second upload,
or assumption of actual success. Tests use synthetic forms. A future
single authorized public fixture probe can identify remaining schema
failure; not part of C008Y installation.

## Browser privacy audit

Existing image_proxy remains disabled; current user manually reports
good browser results. Prior Q10 HTML had 23 external media tags.
Upstream native image_proxy routes previews through the instance,
but existing ingress intentionally blocks it and safe SSRF/egress
behavior must be verified before enabling. See
https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/webapp.py
and https://github.com/vinay23is/quietsearch/blob/main/docs/searxng-internals.md
for a practical implementation; this is not our runtime evidence.
Avoid silently breaking the currently useful Standard image UI.

Implemented markup counters for src, srcset, lazy media, stylesheet/
preconnect, inline CSS references; count external origins/types from
a locally exported HAR without printing hostnames, URLs, headers,
cookies or bodies. HAR remains on user's workstation. A HAR is not a
packet capture or full DNS/background traffic guarantee, and user
navigation can legitimately be external. No browser reverse-image
upload UI or thumbnail proxy enabled here. Native UI extension remains
planned after shared attachment routing is reviewed.

## Future guest batch (not the next operator command)

scripts/c006_c007_q11_batch.py from the separate root-owned Q checkout
runs disposable pinned-image extended engine trials and current vs
candidate HTML audit, preserves C005, core fingerprint, listeners and
guard state, removes temporary container. Optional --public-lens
authorizes one known public fixture upload. Do not combine this with
production apply; review provider quality first. No command needed now;
complete C008Y first. [Real pinned-image quality CI](https://github.com/kotaru34/tethys-search/actions/runs/48427924904)
passed. Full evidence lifecycle at this Q11 revision was still
running when checkpoint recorded.
