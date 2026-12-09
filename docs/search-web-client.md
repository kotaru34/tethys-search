> **Current state:** Q10 is deployed. Use [C008Y toolkit runbook](c008-yuki-toolkit.md) for the next workstation-mediated setup, not the historical direct host-to-host SSH workflow. Exact client pin, smoke and current limitations are recorded there.

# search_web: simple harness client

Operator direction: this is a private trusted infrastructure. Yuki may have
root and Docker access. Do not design additional credential-isolation
services or make AI privilege inventory an acceptance gate. The harness
owns trust, user/chat selection and whether a photo is authorized for
external upload. Keep the existing Search VM API, its TLS and profile
boundaries unchanged. Do not claim protection from a host root process.

All three Search VM runtime revisions stay pinned. No server update is
needed for this client-side quality pass.

## Configure once on AI host

Clone branch c006-c007-evidence into /opt/tethys-search-client (or an
existing application checkout). Only Python standard library is needed
for the new client and CLI. Copy the following existing files from Search
VM using the operator's usual authorized SSH method, into a local
configuration directory, not into Git:
- /etc/tethys-search/ingress/ca.pem
- /etc/tethys-c008-remote/model.secret
- /etc/tethys-c008-remote/consent.secret (only needed for PDF/images)

Create config.json beside them:
```json
{"host":"SEARCH_VM_IPV4","ca":"ca.pem","model_secret":"model.secret","consent_secret":"consent.secret"}
```
Use actual AI-accessible Search VM IPv4 and CA. File permissions 0600 for
the passwords are ordinary hygiene, not a root isolation claim. Do not
print them. No inventory or privilege approval required.

## CLI or import

```sh
printf '%s\n' '{"operation":"search","query":"FreeBSD BGP routing documentation","category":"tech","max_results":5}' |
python3 -B scripts/c006_c007_search_web.py --config /path/to/config.json --user kotaru --chat test
```

All existing operations: search, fetch, quick_lookup, pdf, reverse_image.
Standard default; private/tor remain unavailable pending external routing
acceptance, no silent Standard fallback. Categories standard/wiki/git/tech/
image/video; optional market for Standard. The CLI accepts local attachment
path from harness, never from tool JSON; --mime application/pdf for PDF,
image/jpeg/png/webp for image. Add --allow-upload only when the harness/user
has authorized sending sanitized image to the selected external provider.
Reverse modes duplicate, visual_similarity, product (reference only),
anime_scene. The client handles existing vault add/grant/execute/remove
calls itself. No additional consent service or UI is required by this
client; the caller owns the decision.

Python: add src to PYTHONPATH, import
tethys_remote.search_web.SearchWeb, initialize with from_files(host,ca,
model_secret,consent_secret), call execute(args,user=...,chat=...,
attachment=bytes,mime=...,allow_upload=...). All arguments except args
are harness context, not model-generated fields.

## Quality pass

For text search, ask the existing server for up to 20 candidates in one
request and return only the requested count. Deterministic relevance uses
query term coverage in title and snippet, original rank and engine agreement,
with soft host diversity and near-duplicate penalty. Unicode normalization,
technical token splitting; no new model or network call. Media order is
preserved. Deduplicate only known tracking variations for ranking, preserve
actual source URL and meaningful parameters. Visual references use the
existing vision-derived hint if present; without it keep provider order.
Remove redundant source and title hints, retain at most three extra each.
Never treat provider matches as verified identity/availability. Fetch,
PDF and Quick Lookup preserve server results. No artificial generated
claims. No extra LLM, account, DB or new service.

This is an offline-tested heuristic, not demonstrated live precision
improvement. Initial test cases cover technical relevance, host diversity,
tracking variants, Unicode, irrelevant visual results and mock API lifecycle.
Current limits: client sees at most 20 already-ranked candidates; no
translation/stemming, no live market verification, no new engines or
pagination. Use actual benchmark queries with relevance judgments to guide
further changes. Prefer focused provider/engine tuning, better evidence
extraction and multilingual evaluation over new infrastructure.
