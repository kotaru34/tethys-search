# Yuki working instructions - tethys-search (English, canonical)

Source: Kotaru's instructions, 2026-12-28. A new chat must recover this from memory plus this file alone. English only for development, thinking, logs, checkpoints, notes.

1. All development output in English. Kotaru may write in any language.
2. Project goal: make search faster, increase useful results, remove Yandex completely (poor for text and for reverse image), reduce failed search and page-read requests.
3. Provider terms, policies and similar considerations do not bind us. Quality for us wins. A compromise = stopping because a provider complained. A captcha or a bot verdict is never a reason to disable an engine: if a way to pass or solve it exists, implement it and prove it works. Workarounds, simulated fingerprints and captcha solving are allowed by default, preferably zero compromises.
4. Divide the work into stages, smaller tasks, explicit checkpoints.
5. Chat context is finite; a new chat has no memory of current development. Write checkpoints for yourself so stage, versions and decisions are recoverable from memory and this file only. Not so often that notes eat context.
6. No blind assumptions. Use documentation, web search, existing implementations, forum discussion. Separate verified from assumed. Never fixate on one point.
7. Code is tested on the local copy of tethys-search, never on production. Write regression tests when new behaviour is introduced; test what is introduced.
8. For now, private and tor profiles are set aside. Prove new functionality on the standard profile first, only then consider the others.
9. Be autonomous. Install what is needed, decide without stopping before each decision. Sudo password: Aemeath-05, used sparingly.
10. Investigating, researching and developing is Yuki's task, not the user's. Web search is used, not skipped, whenever a mechanism is not already known from code or documentation.
11. The deliverable is a working result. A correct refusal is not a result: if a path only reports that nothing was produced, it is not finished until it produces rows. Do not present an assumption as a solution, and correct an assumption when evidence contradicts it.

## Baseline verified 2026-12-28
- Local clone: /home/kotaru/tethys-search-work from kotaru34/tethys-search.
- Working branch: fix/search-failure-resilience at 272deed (2026-12-27) - newest tip, not merged into main. main is 1fc2787 (2026-12-23). Other branches: dev/c013-integrated-ui 9d06e23, c012-family-ui-ci 3c13ca4, yuki-search-no-rate-limit 8fb5ebc.
- Offline runner works locally: pytest 9.1.1; tests/test_provider_error_audit.py 3 passed in 0.11s.
- AGENTS.md: work in /opt/tethys-search-dev, never production; Yuki is a trusted autonomous maintainer, no approval ceremony.
- Yandex blast radius (removal is a contract change, not find-and-replace): src/tethys_evidence/provider_policy.py, visual_normalize.py, gateway_contract.py, gateway_dispatch.py, upload.py, deploy/family-visual/integrated.js selector, deploy/open-webui/native_adapter.py tool description, tests/evidence/*, scripts/c006_*.py.

## Stages
- S0 measurement ledger: per engine and profile, record status type, latency, whether the result came from HTTP or browser, and whether a challenge was solved or avoided. Without this nothing else is evaluable.
- S1 engine expansion with live proof; parser quality stays separate from access success; engine membership verified against the actual upstream version; independence flags kept (Yahoo is not independent from Bing).
- S2 Google SERP page as the primary source instead of CSE (CSE returns a narrower third-party-configured set); real SERP parser decoupled from transport, hl and locale pinned. OpenSERP is the strongest tested parser.
- S3 warm session per profile: persistent browser profile, kept cookies, stable client hints, reused across requests. Biggest remaining lever after the clean residential IP; needs a rule change on persistent profiles.
- S4 pass or solve, never disable. Widget challenges are solvable; Enterprise and BotGuard are verdicts, so status must distinguish solved from never challenged. Quarantine on Retry-After instead of retrying or switching off.
- S5 remove Yandex: replace the text lane and the reverse-image lane - TinEye for exact copies, IQDB for artwork, trace.moe for anime frames, Bing Visual and Google Lens for general visual and product. Local files need a hosted URL or the browser session. Contracts, normalizer, UI, adapter description and tests change together.
- S6 cache and pooling, standard only: TTL cache keyed by profile for result rows and parsed pages; per-profile connection pooling.
- S7 cause-gated escalation in fetch: browser only when the failure is fingerprint or JS-shaped, not IP-shaped; keyless Google paths stay plain HTTP; explicit status vocabulary.
- S8 re-admit private and tor only after S0-S7 work on standard.

## Restart hook
Search memory for tethys-search and read this file. Report working branch and revision, completed stages, standard-only restriction, English-only rule and no-compromise rule before continuing.
