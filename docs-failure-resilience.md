# Search failure resilience (native adapter 0.9.3)

The visual merge previously reported unavailable and kept the real provider
failure only in `providers[]`. The gateway replaced the top-level reason
with backend_unavailable; the compact tool dropped provider diagnostics.
The root worker also collapsed timeout/TLS/transport errors into provider_failed.
The new bounded projection preserves fixed codes, stage, HTTP status and
provider identity without exposing raw traces.

The native client suppresses failed equivalent calls per trusted user/chat/turn
and resolved image digest (not attachment index). Failure entries are RAM-only,
bounded to 256, expire after 300s (30s without a trusted turn ID), and never store
the image, raw results or query. The existing successful image cache is unchanged.
Two outage failures within 30s open a scoped circuit for 30s; one half-open probe
is allowed after cooldown. Open circuits never change the selected profile.
The slash between provider modes is intentionally not an automatic image fallback:
each external image destination requires its existing, separate consent grant.
Optional fallback_query enables one textual search of independent evidence in
the original profile after a provider-stage failure/no results; no attachment
or image URL is sent and the visual error remains visible. Omit the query when
no independent clue is available.

One automatic retry is permitted only on a prompt (within 2s), explicit c005_busy (the operator did
not acquire its job lock); ambiguous network failures, challenges, worker fault
markers and other errors are not retried. The retry reuses the already validated
backend plan, not a consumed grant. The root broker caps visual operator work
at 160s (attachment) or 210s (URL) and the native client shares a 190s/240s network deadline among visual
operations, consent requests, fallback and cleanup (TTL if cleanup cannot be
confirmed). Other native operations keep a 395s network budget. Socket/worker
startup/cleanup can add overhead; these are not hard end-to-end UI wall-clock
guarantees. Native trusted AI transport no longer artificially paces requests;
the existing family quotas and gateway concurrency lane remain.

## Deploy
On the Search VM, as usual, use a fresh root-owned clone of the reviewed
branch/commit, and run `sudo python3 -B scripts/replace_search.py`. Preserve
the reported replacement backup. Do not run --reset-core. Verify the four
API sockets and selected profile with a test image you are authorized to submit.
Inspect the fixed error/stage/provider codes if the live provider still fails.
Never clear the fault marker to force progress.

On the Core host use a checkout of the same revision:
`python3 -B scripts/update_owui_simple_tool.py --port 3000 --sync-community`
(use the actual local port). This keeps the tool ID/grants and rotates the
Community source pin; it may recreate the container. **Before deploying,
inventory the current container image and all live-only hotfixes** (including
NInfer cache lifecycle and dispatcher diagnostics), and have their reviewed
reapply procedure or a persistent rebuilt image ready. Do not recreate a
production container if that inventory/roll-back is missing. The update command
reports a local tool rollback JSON and preserves existing grants. The WebUI
discovery companion must be built from its corresponding branch or installed
after recreation using its ops/hotfix-search-failure-resilience.py (first --check). Verify actual live chat behavior rather than only registry
receipt; roll back both service and tool version if needed.

Focused regressions: from repository root
```sh
PYTHONPATH=src python3 -m unittest discover -s tests/evidence -p test_failure_resilience.py
PYTHONPATH=src python3 -m unittest discover -s tests/evidence -p test_simple_native.py
PYTHONPATH=src python3 -m unittest discover -s tests/evidence -p test_gateway_dispatch.py
```
