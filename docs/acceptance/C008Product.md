# C008Product — live Search migration and existing Core client

Operator-provided live receipts, 2026-12-11. Reviewed release pin: `95de01254adf65e8285c2ae6495fe3278d3c7dc3`; [six-layer CI](https://github.com/kotaru34/tethys-search/actions/runs/48883472864).

## Search

Status: product_runtime_ready_native_and_browser_review_pending. All 20 local checks and 14 TLS checks true. No guard or backend fault. Core loaded product settings, legacy and family authentication preserved, URL grants and cross-chat denial verified, private/Tor denied, one-page scanned PDF OCR complete. Quick lookup 1498 ms (three evidence items, no blocked engines), TLS search 2151 ms (three results), TLS PDF 1097 ms. Fetch 45840 characters, not truncated, no continuation because origin freshness/cache budget.

The pre-restart local CSE diagnostic made zero upstream searches. Both Google CSE and Google CSE Images have retained primary element_response_parser contexts with JSON error code 429. Rounded metrics ratios 80 and 100 respectively, not exact event counts or measured current failure probability. Metrics enabled, configured suspension 180 seconds, active suspension and provider quota scope unknown. This is historical in-process evidence, not a new provider failure observation. The successful lookup uses the fast pool and does not establish CSE availability.

## Core

Status: owui_client_ready. Version verified. Candidate source SHA-256 `51440c7a8d1393671d662b2c57d3beaa1b5e51c134c25bedac169ca4999196c4`. All nine checks passed using existing client configuration. No registry or client configuration mutation. Tech: 5 results/2978 ms; image: 3/1428 ms; video: 3/2297 ms; lookup: ambiguous with 2 attributed evidence items/6432 ms; fetch: HTTP 200/5009 ms; synthetic PDF: 1 page; private/Tor blocked immediately; unsafe image URL denied/5115 ms. The summary does not attribute image results to engines.

Remaining: existing registry tool update at exact reviewed source, actual chat and attachment acceptance, authenticated family browser review, fresh fixed public CSE/thumbnail observations, live Lens and external profile gates. HTTP thumbnail route remains off; no C009/C010 advancement. No secrets, raw provider responses or user queries retained here.

## First real native chat — 2026-12-12

Operator-provided screenshot of a native Yuki tool call after the editor handoff: operation quick_lookup, category wiki, fixed public test query FreeBSD, max_chars 4000. Output `ambiguous`, `fast_preview`, lookup 2011 ms, `search_status: partial`, cache miss with 60s remaining TTL. Wikipedia returned two excerpts from the same reference URL; Wikidata timed out without suspension. Yuki visibly cited Wikipedia and disclosed the missing independent confirmation. No additional call or full fetch visible. Accept native quick_lookup invocation and result consumption, not independent source-hash verification, every operation or complete engine availability. No actual PDF attachment, reverse-image attachment or URL upload accepted yet. No raw screenshot, user identifiers or private conversation content retained.

## Actual PDF and visual attachments — 2026-12-12

Operator screenshots show native search_web status ok on a real ~316.5 KB educational PDF attachment, followed by a substantive summary. Model reports text-layer reading without OCR. A separate natural anime-identification request with an attached frame produced two native search_web calls, final status partial, a model-reported trace.moe similarity of 99.2%, episode/time range, follow-up source links and explicit uncertainty about the original-language title. This establishes functional native chat attachment consumption as observed; tool result panels were collapsed, so exact arguments, cleanup receipt, source independence, exact identification and parser internals are not independently verified. No screenshot, private filename or attachment content retained. The successful direct-public-image URL flow remains a separate final native test; use one small deliberately selected public raster without query/fragment or attachment. Existing source pin and runtime remain unchanged. The ordinary thumbnail proxy is deferred.

## Direct public URL chat test — 2026-12-12

The operator screenshot shows a model refusal without a visible native call: model says reverse_image only reads attachments. Do not classify as backend or acquisition failure. Exact reviewed product adapter (95de012) documents URL input in both operation and url descriptions; its explicit-URL regression verifies no attachment access and rejects attachment_index mixed with URL. The live Core candidate smoke already verified unsafe URL denial, not successful public URL provider execution. Actual installed source/schema and model instructions remain unverified. Next diagnostic is one explicit invocation in a fresh chat with the existing tool enabled, no attachment or built-in search. On continued refusal inspect actual tool version/spec and model instructions, not provider retries. No private chat content or screenshot retained.

## Explicit URL invocation follow-up

Operator screenshot shows correct visible arguments and actual minimal `invalid_request`, `profile: standard`, `error: unexpected_fields`. Historical client ee435482 excludes url in ALLOWED reverse_image; reviewed product 95de012 includes it. The error and previous attachment-only model description are consistent with historical client behavior. Exact registered source, selected tool and loaded module remain unverified. Earlier successful chat operations do not distinguish the versions. Inspect Production source and exact release artifact before further requests; no provider failure established.

## Client correction and successful public URL chat flow — 2026-12-12

Operator confirmed the registered Workspace tool had version 0.1.0. That explains the old attachment-only contract and minimal unexpected_fields response; the live Core smoke had tested the generated candidate independently of the installed registry. Following correction, a new screenshot shows a native search_web call with final status partial on the explicit public PNG URL. The model reports Yandex CBIR visual_similarity leads, weak visual relevance, identity_verified false and distinguishes ranking heuristics from probability. Accept functional URL invocation/result consumption as observed, not a confirmed exact visual match, independent installed-source hash or raw cleanup verification. Prior quick lookup/PDF/anime-frame chat observations occurred before this correction and demonstrate backwards-compatible server behavior with the old client. New candidate separately passed all nine Core checks and native adapter regression. A brief real attachment regression after upgrade remains desirable to fully close same-version chat evidence. No provider retry requested for this weak result. No screenshot or private identifiers retained.
