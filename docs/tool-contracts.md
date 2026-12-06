# Draft model-facing contracts (not implemented)

All tools use JSON; no base64 in LLM prompt. Version contract before implementation. Profile enum: standard, private, tor. Fixed-profile sessions may omit profile; server binds it from authorization. Reject mismatches and invalid combinations, do not silently downgrade.

## search_web

Text input:
```json
{"query":"WireGuard network namespaces","category":"tech","profile":"standard","limit":8}
```
Categories: standard, wiki, git, tech, science, image, video, news, packages, community, onion (Tor only), reverse_image. Engine names are internal. Optional language/time range, safe search and bounded limit; category mappings are policy, not provider guarantees.

Reverse image input (exactly one image source; no query required):
```json
{"category":"reverse_image","image":{"attachment_id":"opaque-authorized-reference"},"profile":"standard","limit":10}
```
```json
{"category":"reverse_image","image":{"url":"https://example.org/image.jpg"},"profile":"private","limit":10}
```
Optional purpose hint: general, exact, artwork, anime_scene. Source can also be a previously authorized image result ID. Use scoped upload permission/confirmation where needed. Server decides allowed providers; send bytes only to approved providers, avoid public temporary hosting. URL-only providers cannot automatically consume private attachments. Return source page, matching image URL where safe, title, provider/provenance, match type, provider-specific score if available, and optional episode/timestamp for anime. Scores from different providers are not directly comparable. Reject face-identification requests.

## fetch_url

```json
{"result_id":"opaque-profile-bound-result","mode":"auto"}
```
```json
{"url":"https://example.org/article","profile":"private","mode":"documentation"}
```
Modes: auto, article, documentation, full, rendered. Default adblocking; explicit scoped exceptions never override network or SSRF restrictions. Return compact Markdown, canonical URL, source metadata, profile, retrieval time, truncation status and warnings. Opaque result reference enforces original profile server-side; raw URL needs explicit or session-bound profile. Prevent ordinary client fetching private references.

## quick_lookup

```json
{"query":"BIRD Internet Routing Daemon","context_hint":"BGP routing software","profile":"standard"}
```
Return status, entity, 1–3 sourced sentences, source URLs, retrieved_at and method. Ambiguous or conflicting claims return candidates/evidence rather than an invented answer. No extra LLM.

## Common response

Include schema version, status (ok, partial, ambiguous, insufficient, conflicting, blocked, unavailable, unsupported, rate_limited, invalid_request), profile, retrieval time, results/evidence, warnings and bounded provider errors. Result references are server-issued, authorized, expiring and profile-bound; never rely solely on model-provided profile ID. No private payload in logs. No automatic fallback across profile. Do not load private result thumbnails in the client or send links to an uncontrolled fetcher automatically.

## C005 local prototype (operator-only)

The local fetch command accepts JSON on stdin with `url`, `profile`, `mode`, `max_chars` and optional `adblock_allow` (exact host exceptions only). It emits structured JSON with status, retrieval metadata, bounded Markdown and truncation information. This is not a remote API or a model-facing tool. Arbitrary URL fetch currently admits standard only after local acceptance; fixed public smoke exercises all three profiles. Opaque result IDs, attachment authorization, authenticated gateway binding, image retrieval and Quick Lookup remain subsequent gates. See [C005 runbook](c005-fetch.md).
