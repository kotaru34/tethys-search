# Q13 — fast conversational lookup and visual lead quality

2026-12-10. Operator reports real-chat Quick Lookup usually takes 5–10 s, results are useful but verbose, and visual references from Yandex often lead to many expensive speculative searches. No actual user query or attachment retained.

## Lookup changes

Exact upstream SearXNG pin 8db8dcca1d56edcc537a5094384b6d32fa264ae4 inspected:
https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/webadapter.py
and https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/search/__init__.py
support request-local timeout_limit. The configured Wikidata timeout is 8 s. The 2 s fast-path limit bounds the aggregator wait, not necessarily every upstream worker or total end-to-end latency. Existing client pacer (2-token burst, 5.1 s refill) also contributes latency. Do not weaken ingress limits. Separate timing in native status event, not model text. Exact production measurement remains pending.

Zero-fetch lookup uses small admitted pools, one request, default 1100 excerpt chars, at most five conservative topic groups. Wiki structured provenance retained where present. Explicit fetch_top 1–2 retains existing deep extraction. No automatic provider retries, no additional model. Distinct interpretations and numeric disagreement retained. Lexical aliases are weak context signals, not identity. Native tool docs prefer lookup for short conversational context and broader search/fetch only where justified.

## Reverse-image research and changes

Actual PicImageSearch revision 784713e546273a09aae4b247a8b6f798825efafa:
https://github.com/kitUIN/PicImageSearch/blob/784713e546273a09aae4b247a8b6f798825efafa/PicImageSearch/engines/iqdb.py
and model/iqdb.py use multipart file POST and parse result tables; iqdb.org homepage documents artwork indexes and bot checks. Our independent bounded parser and transport candidate explicitly reject challenges/redirects. Test only existing public trace fixture, no general attachment admission. IQDB similarity is provider-specific and not exact identity.
Same upstream engines/google_lens.py uses v3/upload and explicit result links (products/visual/exact). Our Q11 candidate has a materially changed consent parser and can be evaluated once on the existing public bottle fixture; not a new production provider.
engines/saucenao.py uses API JSON and optional API key, free-account quotas documented by upstream client; actual keyless availability unverified. No account or payment created. engines/ascii2d.py uses /search/file and optional feature-search navigation; not yet implemented. TinEye URL-only path is not a substitute for chat uploads; paid API disabled. Existing Bing path hit provider access/signature limitations. Keep Yandex as admitted fallback until another provider passes representative guest evidence. No mass uploads, no private content to new providers.

Native visual ranking prefers explicit source leads and contextually relevant candidates without claiming exact identity. Successful identical reverse-image result is cached for 90 s, max 8 entries/512 KiB, same user/chat/profile, original byte digest and exact arguments; no raw image retention, no cached failures, no stale budget on cache hit. Existing upload authorization still required.

## Q12 integration boundary

Evidence gateway now projects media/canonical references and requires positive explicit origin freshness to retain a fetch snapshot. Old C005 provides no hint and is therefore not cached. C005 candidate 69df1a9791f37f1d2ec205b308368a008398a83c passed offline and browser validation. Internal 48k evidence request and installed runtime still unchanged; 160k extraction and coordinated reversible C005 migration are not yet integrated. No live mutation.

## Read-only guest benchmark

scripts/c006_c007_q13_batch.py compares baseline full-pool and candidate fast lookup on four fixed public cases, alternating order. Captures JSON character size, elapsed time, evidence count, expected source rank and refusal status, not raw query/URLs/excerpts. No actual Yuki latency guarantee. Optional --public-visual tests IQDB and changed Lens consent path on fixed existing public fixtures; no other providers receive uploads. Preserve current C005/Q10, listener and guard state. CI and guest receipt must precede deployment.

## Optional model instruction

Prefer Tethys search_web operation=quick_lookup for brief factual context, unfamiliar names, terms and entities. Include useful context already available; use fetch_top=0 and stop if sourced previews suffice. If ambiguous, use the conversation to distinguish interpretations; do not merge unrelated topics. Use search for wider discovery and fetch for actual document reading or verification. For images, inspect source leads before speculative follow-ups; do not treat visually similar results as verified identity. Never silently change profiles.
