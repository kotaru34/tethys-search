# C006/C007 candidate — isolated evidence and Standard operator integration

## C005 handoff (operator evidence, 2026-12-06)

C005 local receipt completed 18:24:53Z, status local_fetch_ready_external_gates_pending.
Runtime fcb82627d9c18f6148771dce758a2b0b600c06a5; acceptance adcd6be9f94a769874615bc0720a886d76264f90.
91 baseline + 23 fetch tests passed, all 12 receipt checks true. Both CI workflows at acceptance revision succeeded.
RFC 2606 returned 8007 characters in all profiles, with empty HTML title; body identity checks passed.
HTTP ms (standard/private/tor): 702/748/1020; Chromium 4103/3694/4815. All sandbox indicators true; standard unchanged.
Filter snapshot: 45437 domains. These are operator-reported single observations, not an independent benchmark.
External router tunnel loss, capture, reboot/restart, gateway auth/profile binding, onion breadth, dynamic-site coverage and full ABP semantics remain open.

## Candidate only — not a deployment

The branch deliberately does not modify C005's source inventory, root-owned installation, dependency lock, firewall, namespaces, or acceptance receipt.
Do not merge or deploy this branch to the live C005 checkout yet: C005 is revision-pinned.
No daemon or public API. The candidate adds a root-only operator CLI, one-shot offline worker, separate fixed-destination network worker and disposable CI systemd fixture. Guest smoke runs from a separate checkout; production gateway and receipt promotion are not implemented.

### C006

- Byte attachment admission (8 MiB), raster JPEG/PNG/WebP single frame, maximum 16M pixels, 2048-pixel edge. Optional guarded Standard public HTTPS image fetch (2 MiB, no query string, no redirect, raster MIME), then identical offline normalization.
- Rebuild into fresh JPEG canvas after EXIF orientation; discard metadata including GPS, produce SHA-256 and difference hash.
- PDF text-only extraction with strict parser, 40 pages / 48000 characters, original page labels; encrypted input rejected; no OCR or embedded attachment extraction.
- Parser calls require an external offline sandbox with hard memory/CPU/time limits. Input size alone does not bound parser expansion or execution time. Candidate worker refuses root or non-loopback interfaces; CI systemd fixture applies DynamicUser, PrivateNetwork, memory/CPU/time/task ceilings and strict filesystem protection.
- Root operator may explicitly consent to uploading the freshly normalized JPEG to trace.moe (raw POST). The official TinEye paid multipart codec is retained for offline fixtures only; live operator and worker boundaries reject it. Fixed HTTPS endpoints, inherited C005 DNS pinning/TLS, no redirects, retries, arbitrary headers or automatic fallback. Original URL and metadata are not passed to the upload provider. Pixels may still contain sensitive information. Provider scores are not proof of identity.
- Reuses the accepted Standard UID and nftables guard under the C005 global lock; the offline parser is a different dynamic UID with loopback only. Application endpoint restriction is not a kernel per-host allowlist. Private/Tor reverse upload and arbitrary live lookup are denied. Root consent is not a future gateway authorization token.
- Trace.moe is anime-specific; official TinEye is general but real results require a paid key. A separate fixed public melon-cat URL probe tests the existing SearXNG TinEye engine without changing settings, no automatic fallback or paid request. The subsequent operator probe succeeded (10 attributed matches, zero unresponsive engines). General free attachment search, SauceNAO/IQDB and supported Lens/Yandex/Bing options remain open.
- Attachment upload requires explicit destination-specific consent, fixed broker allowlist, no redirects and no public temporary file hosting.
- Sources: https://github.com/soruly/trace.moe-api/blob/master/swagger.yaml ; https://docs.searxng.org/_modules/searx/engines/tineye.html

### C007

Deterministic Unicode tokenization, bounded extractive passages, BM25, query coverage and title overlap, modest structured-source preference, canonical URL and near-duplicate suppression, up to three source-attributed excerpts, heuristic numeric disagreement.
No generated summary, no embedding model, no extra LLM. Score is relevance, not truth or calibrated confidence.
Same-profile rows are an internal contract and must come from a trusted orchestrator; the core does not fetch or authorize sources itself. The root-only Standard live path now calls the existing loopback SearXNG JSON endpoint, bounds normalization to 12 snippets, optionally fetches up to two leading documents through accepted C005, then runs the offline ranker. Provider order, not an optimal query planner, controls which two pages are fetched.
Limits: 24 sources, 48k characters per source, 16 passages per source, max 384 passages, 300–6000 evidence characters. Metadata adds to JSON size. No stemming or deep entity resolution; query-focused screening scans the full bounded document before retaining the best 16 passages per source. Numeric disagreement is a heuristic only, not fact checking.

## Guest candidate smoke (separate checkout)

Keep /opt/tethys-search exactly at the accepted C005 revision above. Clone this branch to root-owned /opt/tethys-search-evidence and check out the reviewed candidate commit (detached is fine). Do not merge to main or update the accepted C005 checkout. Install only missing Debian distribution packages python3-pil and python3-pypdf; apt verifies repository metadata, but this is not the final production dependency lock. Use `sudo python3 -B scripts/c006_c007_smoke.py` from the candidate directory. It uses generated image/PDF fixtures, consent and profile rejection, live FreeBSD search, targeted C005 fetching, and C005 verify before/after. It prints a bounded JSON report without fixture bytes or provider result text; no receipt promotion. Add `--public-reverse` to explicitly upload the public demo image linked in the trace.moe README and probe the free SearXNG TinEye URL engine with its public melon-cat sample. Neither uses a private image or paid key. External provider failures are reported independently. The operator CLI accepts one bounded JSON request via stdin; never grant it to an agent or web service. No new listener or persistent unit. Remove candidate checkout only after review; do not remove shared C005 state. If guard remains after a failed network job, do not flush it; inspect processes and ownership first.

Sources: https://github.com/soruly/trace.moe/blob/master/README.md ; https://github.com/TinEye/pytineye/blob/main/pytineye/api.py ; https://help.tineye.com/article/182-using-the-tineye-api-to-determine-if-an-image-is-a-stock-photo

## Live candidate receipt (operator evidence, 2026-12-06)

Revision 5eed6c35545732a669e36b87eb98050090a31ca8; status candidate_core_ready_provider_gates_pending.
All ten required gates passed; 11 of 12 total checks true. C005 verified before and after.
Debian python3-pil 11.1.0-5+deb13u4, python3-pypdf 5.4.0-1. These are observed package versions, not a production lock.
Generated image and PDF passed in 1026/1027 ms. Invalid image, profile mismatch, absent upload consent and private reverse admission all correctly denied.
Offline lookup returned 40 evidence chars in 935 ms. Live lookup returned 341 evidence chars from 12 snippets and one fetched document in 6572 ms, no unresponsive engines. This proves integration, not relevance or answer quality across topics.
Trace.moe live fixed public upload: HTTP 200, 10 normalized matches, best similarity 0.99223, 3820 ms. No paid provider used.
TinEye via SearXNG: zero attributed matches, one unresponsive engine, 9776 ms. Failure is not a successful no-match search. No direct reason in old receipt; timeout is plausible but unconfirmed. Updated classifier exposes bounded reason classes only, no raw error string. Run just the public probe to diagnose; do not loop or bypass challenges.
Official SearXNG docs: https://docs.searxng.org/dev/engines/online_url_search/tineye.html . This engine uses an unofficial URL-search endpoint; do not treat it as an available general attachment search provider.
Cloud Vision and other billing-dependent free tiers are excluded by the operator's subsequent account policy; no integration or account creation.
No additional private attachments or provider calls were made when recording this receipt.

## Operator decision — accountless visual/product search (2026-12-06)

Follow-up receipt at 89521c1134f0fb563c717260744c24d46cbf6893:
`{"status":"ok","provider":"tineye_searxng","attributed_matches":10,"unresponsive_engines":0,"provider_error_classes":[]}`.
All twelve original test dimensions have now succeeded across separate guest runs, not a single 12/12 receipt. TinEye URL lookup is verified for that public fixture only. Earlier failure reason remains unknown.

- No personal accounts, no required paid service or billing-dependent free tier. An exclusively technical pseudonymous account may be considered by the operator only if it can be repeatedly used free of charge, requires minimal disclosure and minimal upkeep. No account is created automatically. Unofficial endpoints are acceptable; transient errors and changes must be reported, not masked.
- Distinguish exact/modified image copies (duplicate), anime scene matching (anime_scene), visual similarity (visual_similarity) and object/product identification (product). A live TinEye URL success does not satisfy visual/product or attachment search. dHash is not an object recognition algorithm.
- Prioritize Bing Visual Search and Yandex CBIR accountless web endpoints, then evaluate Lens as a separate optional visual provider (not a general Google Images text-search engine). The first two support finding similar objects/goods in their public products. Actual automated access is unverified. No CAPTCHA evasion, session-account requirement, public image staging, or undisclosed upload fallback. Provider-specific consent, short-lived request tokens, fixed endpoint and method scopes, bounded output, fail-closed challenge/rate-limit handling. No private/Tor external upload admission yet.
- For a photo of a custom bottle taken in real life, return distinct candidate product links, titles, provider attribution, match type and evidence. A plain base bottle can be an analogous product even when the exact print is not available. Never call it an exact product without corroboration. Preserve provider rank, do not convert rank to fabricated confidence. Consider crop of target object in offline worker and OCR/text cues only where useful; existing Yuki vision can supply text hints for ordinary SearXNG search and C007 corroboration, no additional LLM required.
- Acceptance: an independently photographed known object (not a copied catalog image), visually similar product results with independently verified links and model/brand where present; a custom-decorated object where base model and design are separate; an unknown item/no-result or provider failure case. No synthetic fixtures alone can close this requirement. Public or expressly consented test photos only.
- Sources: https://www.bing.com/visualsearch ; https://www.yandex.com/support/browser-mobile-android-phone/en/useful-features/search-image ; https://help.tineye.com/article/235-can-tineye-find-similar-images-does-tineye-do-facial-recognition ; https://pic-image-search.kituin.fun/engines/bing/ ; https://pic-image-search.kituin.fun/engines/yandex/ .

## Accountless visual search candidate (C006)

Implemented a separate `visual_search` root operator operation, not a public API.
Accepts one image input (bounded public HTTPS URL or base64 attachment), explicit list of one or two providers (`yandex_cbir`, `bing_visual`), Standard profile, explicit consent, mode (duplicate / visual_similarity / product), optional crop in integer thousandths after EXIF orientation, optional text hint, and max_results 1–20.
The original file is decoded only by the offline worker. Crop/normalize once, then upload the cleaned JPEG only to explicitly selected providers. A C005 guard and lock protect each network operation. No automatic account creation, paid endpoint, cookie persistence, public staging, signature synthesis or CAPTCHA bypass. Yandex and Bing permit at most two same-origin /images/search GET transitions after 301/302/303 only; 307/308 never cause a repost. Bing then permits a fixed insights POST with a provider-issued token; if the page requires an image signature, stop and report provider_signature_required. Provider endpoints are experimental, and neither guest availability nor result schema is assumed. The provider-policy registry distinguishes candidates from guest-verified trace.moe and TinEye URL lookup.

The parser recognizes Yandex initialState.cbirSites, cbirSimilar and cbirMarketProducts and Bing PagesIncluding, VisualSearch and product action sections. Unknown/missing schemas are not accepted as empty results; image expired, CAPTCHA, login, rate limiting, off-origin redirects and malformed replies are classified. No JS or third-party HTML execution. Only explicit page/merchant URLs are returned; no thumbnail fetch, opaque click-wrapper resolution or automatic source navigation. Some upstream results may be omitted where page URL fields are absent. Reciprocal-rank fusion deduplicates URLs, preserves provider attribution, promotes product candidates and optional text-hint overlap. Result scores are heuristic, not calibrated similarity, and identity_verified is always false.

Guest probe: `sudo python3 -B scripts/c006_c007_visual_smoke.py --public-photo`. The operator flag explicitly consents to sending a public CC BY photo to Yandex and Bing. Fixture: Nalgene Wide Mouth water bottle, photo by Olgierd, 24 Aug 2019, CC BY 2.0; https://commons.wikimedia.org/wiki/File:Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg ; license https://creativecommons.org/licenses/by/2.0/ . The original is cropped to the bottle and re-encoded, not a catalog image. No text hint is passed; a Nalgene title is an informative signal, not independently verified identity. The probe emits at most ten public candidate links and titles, provider outcomes, rejection checks and C005 before/after status. It never uses an operator's personal photo, paid key or repeated automatic attempts. New unindexed and custom-decorated object gates still require expressly consented photos and independent review. An unavailable provider is not a successful visual search. No new dependencies are required on the accepted guest.

Implementation references (public client protocols, not copied libraries):
https://github.com/kitUIN/PicImageSearch/blob/main/PicImageSearch/engines/yandex.py
https://github.com/kitUIN/PicImageSearch/blob/main/PicImageSearch/engines/bing.py
https://github.com/ScrapingBee/yandex-reverse-image-api/blob/main/README.md
https://github.com/kitUIN/PicImageSearch/blob/main/PicImageSearch/model/bing.py
The ScrapingBee service itself is not used.

## C008 preliminary trust contract

The new gateway_contract module is an internal, executable request planner, not a daemon, authentication layer or root executor. The future authenticated gateway creates a trusted Principal (user/chat/profile ACL) independently of the model arguments. The in-memory attachment vault admits at most 16 objects and 32 MiB, 8 MiB each, for 10 minutes. A trusted user-facing path issues 2-minute single-use grants bound to the exact attachment digest, owner/chat, profile, mode, provider set and crop. The planner consumes the grant atomically before handing bytes to an internal backend. Removing or expiring an attachment revokes its grants. RAM lifetime is bounded by lazy pruning on vault operations; not a secure-memory erasure guarantee.

Supported planned operations: search, quick_lookup, fetch, pdf, reverse_image. Categories: standard/wiki/git/tech/image/video. Profile names are explicit; only Standard is admitted until the remaining C004/C005 external and gateway gates pass. No automatic downgrade. Tool JSON cannot assert user identity, consent=true, raw filesystem paths, arbitrary API keys or raw attachment bytes. Consent IDs must originate from the trusted user-facing consent path. Model does not receive root privileges. Actual authenticated listener, transport authentication, persistent service isolation, rate limits, trusted Telegram/OWUI attachment ingestion, category-to-engine mapping and backend dispatch are still outstanding. Do not expose the root operator CLI directly to an AI tool.

## Visual guest fixture acquisition follow-up

Operator receipt at a2d19376598ae303a57a00d2421d96f8b81f4b4b: all five mandatory isolation/admission checks passed, C005 verified before/after. The photo acquisition returned image_http_status in 2307 ms, with zero provider entries. This did not test Yandex or Bing. The exact upstream HTTP code was not retained by that revision.

The canonical original file is confirmed on Wikimedia Commons, 1500x1127 JPEG, photo by Olgierd, CC BY 2.0. The fixed nalgene_public fixture now tries the canonical Wikimedia image URL followed by the same photograph's original Flickr URL listed in Commons structured data (https://live.staticflickr.com/65535/49126638208_54b49566d0_o.jpg). The Flickr source is documented, but live accessibility is not verified. Each acquisition attempt reports source name, status, HTTP status when available, MIME and byte count when successful; no error body or image bytes in receipt. No arbitrary fixture URL, no redirect relaxation, no retries to the same host, and no provider upload until the image is acquired and normalized. At most one upload per explicitly selected provider. Distinguish candidate_visual_fixture_unavailable, candidate_visual_preprocessing_failed and candidate_visual_provider_unavailable. Offline fixtures verify both-source failure, mirror success, no repeated upload, normalization failure, and denial before network. A guest run is still required.

## Visual guest transport follow-up

Operator receipt at ad1391ca2b96288c48ad4fcbb33a5d5ac92c2b42: Wikimedia returned HTTP 200, 811714 bytes, image/jpeg. Normalization completed and both visual providers were attempted; Yandex returned ambiguous_header, Bing provider_redirect_blocked. Both unavailable, zero results, total 7542 ms. All five mandatory isolation/admission checks passed, C005 verified before/after. The original report did not distinguish the duplicated header or redirect destination, so the upstream cause is unconfirmed.

The next candidate records up to four HTTP events per provider: request method, response status, duplicate critical header names, fixed redirect origin/path classification. No raw Location, query values, cookies, session IDs or bodies in diagnostics. On redirects the body is discarded, so duplicate body-only headers do not prevent inspecting a unique Location. Duplicate Location still fails closed, and duplicate critical framing/encoding/Location headers on consumed HTTP 200 bodies still fail closed (equivalent MIME duplicates handled by the subsequent compatibility patch). Only same-origin exact /images/search GET transitions after 301/302/303 are permitted, bounded to two with loop detection. No 307/308 repost, cross-origin follow, arbitrary path, account or challenge handling. Tests cover these cases and diagnostic redaction. Guest availability and actual product matches remain unverified.

## Visual guest HTTP follow-up

Operator receipt at ece9ae24ba827af61bc6530c7346d34a24be61be: Wikimedia returned 429; the same photo was acquired from Flickr (HTTP 200, 288064 bytes, JPEG). Yandex returned POST 303 to same-origin /images/search, then GET 200 with duplicate Content-Type; Bing returned POST 302 to same-origin /images/search, then GET 302 to a different same-origin path. Neither produced normalized results. All mandatory admission/isolation checks and C005 before/after passed.

Visual-only compatibility patch: accept duplicated Content-Type only when all values specify the same supported media type and no parameter other than optional UTF-8 charset, with a bound of eight values. Conflicting media, incompatible charset, combined comma values, duplicate framing/encoding/Location remain denied. Diagnostics include only enumerated MIME types and normalization flag. Bing permits same-origin exact /images/detail/search as GET-only, documented by Microsoft Edge policy (https://learn.microsoft.com/en-us/deployedge/microsoft-edge-policies/defaultsearchproviderimageurl); this is a plausible route, not confirmation of the actual redirect. Unknown same-origin routes remain blocked; diagnostic route shape uses only a fixed vocabulary of literal path segments, everything else redacted. No query values, tokens, cookies or raw Location. No new account, signature synthesis, challenge bypass or cross-origin redirect. Live product results remain unverified.

## Visual guest import regression

Operator receipt at bd9ed4ea5dec09058bdad4291373dd0e738dad84: Flickr acquisition succeeded (288064 bytes, HTTP 200), both visual workers reported worker_failed with no HTTP trace. All five mandatory admission/isolation checks passed and C005 verified before/after. CI run 47694815326 independently identified a SyntaxError in visual_transport.py line 24: an unterminated MIME regular expression and accidental duplicated module text, caused by replacement-string interpolation while composing the patch. This is a local implementation regression, not evidence about provider availability. The transport was reconstructed from ba5836d446ad861d11601878f97bd2e95681effe, preserving bounded GET route and MIME equivalence changes. Worker import errors now have a fixed explicit code, visual_module_import_failed; CI compiles candidate sources before dependency installation. Do not issue guest deployment instructions for an unconfirmed candidate CI revision. No change to C005 or provider policy.

## Visual guest schema follow-up

Receipt at 64a1081952a47ba2229763a10d8d182353907847: Flickr HTTP 200 (288064 bytes); Yandex POST 303 / GET 200, two text/html headers normalized successfully, then visual_schema_changed. Bing POST 302 / GET 302 to same-origin /search. No matches; all five mandatory admission/isolation checks passed, C005 verified before/after. The transport fix is proven; Yandex response schema/content and Bing visual capability are not. A text-search redirect is not a visual result and remains unvisited.

Next candidate explicitly requests cbir_page=products (documented public CBIR tab), with bounded schema-only diagnostics: byte and state-attribute counts, initialState presence, known CBIR sections and enumerated row-field names/counts, challenge/login/consent indicators. No raw HTML, opaque keys/values, URLs, OCR, query strings, tokens or cookies. The schema summary is revalidated through the offline merger. Bing /search redirect is classified without following it; only a fixed classification of q is returned, never its value. This does not claim that a CAPTCHA, text fallback, or a missing section is a successful search. The smoke accepts --provider yandex_cbir or --provider bing_visual (repeatable), so one can avoid sending another upload to an already-failing provider. Reference for CBIR tabs: https://github.com/ScrapingBee/yandex-reverse-image-api/blob/main/README.md (public schema reference only; no ScrapingBee account/proxy/service is used).

## Visual guest CBIR evidence follow-up

Receipt at 6b66b1ce530d1db9b665d675d80727f5597302ab: all five mandatory isolation/admission checks passed, C005 verified before/after. Wikimedia HTTP 200, 811714 bytes. Yandex POST 303 / GET 200, equivalent Content-Type normalized. Parsed 361880-byte HTML, 3 data-state attributes and one initialState with zero JSON parse errors. No detected login/consent/challenge, preview present without expired/zero-width signal. Provider exposed 106 cbirSites.sites rows, 4 abbreviated sites rows, 40 cbirSimilar.thumbs rows, 5 tags, zero products and zero relatedProducts. The previous normalizer discarded source rows in product mode and could not extract a page URL from similar rows. Actual provider-side image-search result structures are now guest-observed; product identification and result correctness are NOT established.

The next normalizer separates linked visual/product candidates (matches), duplicate/source rows (source_evidence), and provider titles without usable source URL (image_hints). Only explicit candidate page-link fields are interpreted; additional nested field paths are hypotheses, not a confirmed live schema. Known schema vocabulary is expanded with bounded nested field diagnostics, no arbitrary keys/values. Unlinked titles are unverified discovery hints, not fabricated URLs or product matches. Source-only and hint-only evidence returns partial, not no_results or successful product acceptance. Independent smoke checks distinguish visual_candidates, direct_product_candidates, source evidence, unlinked hints, and brand-title signals in each channel. No text hint supplied to provider; no automatic follow-up web query, image fetch or account. Real photographed item and unindexed-photo product gates remain open.

## Visual guest recognition and source association follow-up

Receipt at 17f424dd2edbf7d085098b5e41c53c2d5b089a92: all five mandatory admission/isolation checks passed, C005 verified before/after. Yandex returned 40 similar rows and 106 site rows, zero direct products; elapsed 6168 ms. Top image hint identified Nalgene Tritan Wide Mouth 32 oz, the known public fixture is a Nalgene Wide Mouth bottle. The first source row had the identical title and an eBay item URL; REACHING and Pazarama titles also aligned between sections. Several irrelevant results (aquarium filter etc.) demonstrate that the provider is not perfectly precise. The photo is public and potentially already indexed, so this is evidence of brand/model recognition on this fixture, not independent proof of correct identity or recognition of a novel photograph. Source evidence rows previously labeled duplicate refer to the provider's source section, not verified pixel duplicates.

The new association code indexes known source-page links within the same initialState, with a bound of 120 rows per source section. Correlate a similar image row using exact validated image URL (including query) or a complete normalized title, with unique page required; if both indices match they must agree on exactly one page. No fuzzy title match, automatic fetching, fabricated link or direct product promotion. Preserve link_basis (image_url_exact/title_exact/image_url_and_title_exact), source_rank and provider rank; explicit page link preferred, title association modestly downweighted in rank heuristic. Keep source evidence and unresolved hints separate. Strip known eBay tracking parameters _trkparms/_trksid for ebay.com hosts only, preserving variant and other query values. Smoke distinguishes correlated visual candidates from explicit visual page links and direct products. This does not independently verify availability of the eBay listing, product identity, or a new photo. The next acceptance should use an explicitly consented fresh object photo, not simply repeat the indexed fixture indefinitely.

## Remaining production gates

1. Hash-lock parser wheels for Debian 13 CPython 3.13 amd64 and test resource-limited offline systemd worker against malformed and expansion-bomb fixtures.
2. Safe attachment ID ownership, lifecycle, profile binding, no payload logs, no public staging.
3. Verify free general attachment reverse and visual/product similarity; paid TinEye is disabled at live boundaries. Verify timeout/rate limits, no redirects and fail-closed paths on guest.
4. Standard core smoke passed; structured source provenance and evaluation on heterogeneous sources remain open.
5. C008 internal contract and consent vault implemented; actual authenticated gateway/backend dispatch and Yuki integration remain outstanding.
6. Separate-checkout coexistence passed before/after C005 verify; production install/rollback/verify and revision migration remain open.

Candidate CI and guest smoke use distribution parser packages; this is not a production dependency lock.
