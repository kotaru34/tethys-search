# C009/C010 — product completion and handoff

## Current baseline update — 2026-12-12

2026-12-12 C006ProfileVisualFollowup, candidate 49f99f324ea965e9e93dd51e6dedda720b64be47, installed 5320c38dd47a165ac7983edc4df896b115580883: status profile_visual_attachment_ready; all three required checks true. Both profiles acquired the alternate public Flickr fixture (HTTP 200, 288064 bytes each) and completed actual image attachment add, one-use grant, Yandex execution and removal. Private 16345 ms, Tor 22101 ms; both partial, provider HTTP 200, 3 matches and 3 source references each, content/provenance observed. Prior IQDB successes in both profiles and Private trace.moe success stand; Tor trace.moe HTTP 403 remains an external provider limitation, cause not established, no equivalent retry planned. The original Wikimedia URL acquisition failure is separate. Partial visual results do not prove exact identity or result relevance. Exact follow-up CI 48926933490 passed. Production Search remains 5320c38d; native 0.8.0 artifact 16596101202 from release CI 48926000559. Current registered 0.8.0 chat use not yet observed. No additional Search migration needed for this acceptance.

The older sections below describe historical acceptance checkpoints and must not be used as current production revision instructions. Current network-profile parity is established for search/media/packages, preview and single-document lookup, web retrieval, Tor v3 onion search/fetch and reverse-image routing with the provider-specific limits above. Two-document lookup has offline evidence only. Native 0.7.0 registry formatting was accepted by the operator on equivalent AST; do not repeat formatting diagnostics. Prior Standard workload and staged recovery observations remain historical, not a fresh benchmark of 0.8.0. The independent backup restore, authenticated family browser and actual registered 0.8.0 chat remain open. Real upstream tunnel-loss test is deferred at operator direction; do not interrupt the router. No PDF profile parity requirement.


The accepted runtime is ef8e35ea61a2196ac3c2289f00c3f3061cfcc409 (Search Evidence and remote transport); native Open WebUI client 0.5.0. C005 stays independently pinned. The acceptance branch is not a new production release. The product exact CI passed before the live operator migration. Do not update installed checkouts to acceptance documentation or scripts.

## Priority and release definitions

Stop treating each ranking change or provider experiment as a release blocker. The working Standard product has priority over adding providers. Preserve explicitly disabled thumbnail proxy and Private/Tor gateway admission. C009 is not complete until the relevant remaining gates have evidence; a Standard-only handoff may be documented as such without implying the full roadmap is done. Lens/Bing Visual and upstream CSE reliability are separate capability limitations, not grounds for silently breaking the working search stack or repeatedly uploading a fixture.

| Gate | Existing evidence | Next action |
| --- | --- | --- |
| Standard runtime / C005 / OCR / TLS | exact CI and live quality migration receipt | independent fresh pin, manifests, unchanged runtime, rollback material |
| Concurrent requests and resource floor | no full live load evidence | bounded C009 two-lane observation; later sustained load under agreed budget |
| Family UI | anonymous/cross-origin/native proxy denial; synthetic browser fixture | authenticated actual browser, ordinary search and visual page, no cross-origin leak |
| Native Yuki | real chat lookup, PDF and visual observations; URL fixed with 0.5.0 | real PDF and visual attachment on same registered version; existing Core smoke is not registry proof |
| C004 | local namespace/fault CI; phased operator tool already exists | controlled tunnel-loss/recovery and router-side observation, restart lifecycle, onion |
| Recovery | migration's saved before/after hashes; synthetic rollback tests | independent isolated restore of real backup; not a destructive production rollback |
| Provider quality | public observations, parser regression tests | bounded public-fixture evaluation, no automatic retry or admission |
| C010 | existing runbooks | pin ledger, residual limitations, recovery and handoff |

## One Standard observation

Use the existing separate root-owned candidate checkout. No installed checkout changes, service restarts, secrets transfer, new provider uploads or new infrastructure. Require the exact new acceptance CI to pass first. During a quiet window on Search:

```bash
cd /opt/tethys-search-q &&
REV=<reviewed-acceptance-commit> &&
STATUS=$(sudo git status --porcelain --untracked-files=all) &&
test -z "$STATUS" &&
sudo git fetch origin c009-c010-acceptance &&
sudo git checkout --detach "$REV" &&
sudo python3 -B scripts/c009_acceptance.py --revision "$REV"
```

The runner validates the actual accepted receipt (all required keys, true booleans and OCR), both known rollback byte sets, existing installed pins/manifests, C005, socket inventory, isolation, local family negative tests and invariant equality before and after. An observed mismatch stops, not repairs. It requires at least 1024 MiB available RAM and filesystem space before the workload. Exactly two fixed public queries are dispatched concurrently: direct SearXNG Standard backend and model identity gateway. It reports interval overlap, statuses, counts, latency, minimum sampled free RAM/disk, observed host OOM-kill counter change and CPU/memory/I/O PSI total deltas. 512 MiB observed floors and zero OOM-kill increments are required. The 30s latency threshold is an acceptance threshold, not an execution timeout; the existing bounded client/HTTP timeouts still govern. No automatic retry, no raw result titles/URLs, IPs, credentials or hashes emitted. The sampled floors are not proof of no transient spike. The direct backend is not an authenticated browser path, the gateway is not the registered WebUI client, and two overlapping requests are not sustained load. No resource limit is changed.

Expected successful status: standard_observed_external_gates_pending. A provider refusal, empty result or overload stays incomplete; do not loop until green. Low resources stop before the two new queries. Existing migration backup integrity is not an independent restore. If current runtime has legitimately restarted or drifted, inspect the difference locally before revising any acceptance condition. Do not weaken the gate or switch production to this checkout.

## Complete remaining gates without unnecessary production updates

- Authenticate in a real family browser and verify ordinary web/image/video, then reverse-image page with a deliberately selected public fixture, using only existing admitted providers. Use the existing browser audit with a locally held HAR if desired; never export the raw HAR. Review actual browser behavior, not just HTTP status.
- In an actual new Yuki chat using the installed 0.5.0 Workspace tool, test a benign PDF and known public visual attachment; check source attribution and uncertainty. Existing Core smoke can check the generated adapter but is not proof of installed registry source. No need to reinstall if correct.
- For upstream profile acceptance, follow [phased external observation](c004-external-observation.md) using the reviewed production-compatible checkout and an operator-owned router window. Always restore the tunnel even on failure. Observe packet and DNS behavior independently at the router; no private payloads admitted based on endpoint observations alone. Do not combine intentional outage with normal Standard acceptance.
- For recovery, use an isolated restored VM/storage snapshot or approved recovery environment; never overwrite active production to demonstrate recovery. Keep private backups, credentials, topology and actual host identifiers outside Git. Existing migration rollback is a separate operator action, not invoked by this package.
- Sustained rate/concurrency and restart acceptance require a planned quiet window; start within existing limits, stop at pressure or refusal, and do not bypass rate budgets. No automatic reboot or router change in this package.
- Record each gate as observed, incomplete, blocked, or explicitly deferred; cite exact tested revisions and sanitized observations. Full C009/C010 acceptance is not implied by any single receipt.

## Handoff / recovery essentials

Search: production remains at ef8e35e on Evidence and transport; existing C005 deployment, SearXNG image, ingress and network policy unchanged. Core: native Workspace Python Tool 0.5.0, single search_web interface; no MCP daemon needed for current product. Existing maintenance and recovery commands live in [quality migration](c006-c007-quality-batch.md), [product migration](c006-product-migration.md), [C005](c005-fetch.md), [C004](c004-ipv4-profiles.md) and [native client](c008-open-webui-native.md). For explicit quality rollback use the original exact quality revision in the separate checkout and the existing reviewed rollback command; do not apply this C009 branch to production. Review the saved state and legitimate drift first. Private inventories/backup location must be maintained locally by operator; no secrets or topology in public docs.

## Independent Core registry check (no provider traffic)

The previous product smoke ran generated code, not the registered Workspace tool. On the existing Core candidate checkout, fetch the same exact reviewed acceptance revision and run `sudo python3 -B scripts/c009_core_registry.py --revision <reviewed SHA>`. It checks actual Open WebUI v0.13.4, local default SQLite only, the single `tethys_search` row, active flag, exact generated-source hash (or only editor CRLF/final-newline equivalence), 0.5.0 frontmatter and one stored `search_web` schema with 18 fields. It never imports the application, executes stored source, reads unrelated tools or chat/user/model rows, accesses credentials, updates the DB, or contacts a provider. SQLite uses mode=ro and query_only (normal WAL read coordination is possible). Non-default/remote/encrypted DB configuration stops rather than opening a potentially stale default file. No model selection, live loaded module or attachment/chat invocation is proven by this check. Upstream schema references: [models/tools.py v0.13.4](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/models/tools.py), [env.py v0.13.4](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/env.py). The offline tests use real throwaway SQLite, including WAL, missing/disabled/stale/oversize rows, and no stored-code execution.

## Live Standard observation (operator receipt, 2026-12-12)

Exact acceptance revision 8c7b83de33133f05856088d227ed0ff0cbeaf41b; [six-layer CI](https://github.com/kotaru34/tethys-search/actions/runs/48909128324) independently confirmed all six and final result. All 12 live checks passed. Direct Standard 32 results/1826 ms; local model gateway 3 results/2620 ms; intervals overlap. Preflight RAM 4769 MiB, min sampled 4725 MiB, free disk 16981 MiB, 12 samples, zero observed OOM-kill delta, memory PSI zero. No image upload. Production remained ef8e35e. This is operator evidence, not independent Sentinel verification.

## Extended workload and staged recovery

Run the new exact acceptance revision on Search, using the same clean candidate checkout, with `sudo python3 -B scripts/c009_workload.py --revision <reviewed SHA>`. It reuses the accepted preflight, checks actual five saved before/after byte sets in a private temporary directory using the existing atomic writer, simulates a known partial rollback and reconstructs the forward state; cleanup is checked. No production config writes; this is a staged revision restore, not an independent VM/storage backup recovery. The existing maintenance lock serializes product migration against the workload.

Three waves at t=0/20/40 seconds, one direct public backend search and one distinct public gateway search per wave, same synthetic principal. One generated PDF per wave via existing local consent/model flow, then remove the attachment. At most six new external text queries across both lanes, no image uploads, no private payload. First cacheable successful gateway response is repeated once before expiry and must preserve results, retrieval timestamp and remaining budget. A partial response is not retried. Require budget decrement 6→0 across three searches and three local PDF operations, then exactly one seventh LOCAL PDF attempt inside the same window: it must return request_budget, not backend_busy. Timing, pressure or provider failure can yield incomplete; never retry to force a pass. Stop dispatching new work at resource floor, OOM change, failed wave, budget mismatch or sampling failure. In-flight requests retain existing timeouts, no forced termination. This checks paced usage and local gateway quota; not a saturation test, HTTP nginx rate-limit test, or sustained multi-user benchmark. No live execution of this extended candidate yet.

Independent VM/storage restore, authenticated browser, actual native attachment on registered 0.5.0, external tunnel loss/packet evidence, lifecycle/onion and provider quality still pending. No new provider admission or C010 final signoff.

## Live extended workload and staged recovery (operator receipt)

2026-12-12, d3d094a2c338f8225b90ab90c0d9f77d09aeec7e: bounded_workload_and_staged_recovery_observed. Exact six layers and result [48909888653](https://github.com/kotaru34/tethys-search/actions/runs/48909888653) independently confirmed. All 12 system, 8 staging, 3 resource, 5 workload and 9 wave booleans true; three searches per lane and three PDFs succeeded, cache hit 90 ms without quota charge, seventh local PDF denied with 17s remaining. 43.56s workload, 175 samples, RAM 4748→4678 MiB, disk 16980 MiB, memory PSI zero, OOM delta zero. No image uploads or production changes. Not a saturation test, HTTP nginx rate-limit test, or independent VM restore. No Sentinel check in this chat.

Next C004 current profile review: [read-only baseline and optional external window](c004-profile-review.md). Existing Standard production and profile admission stay unchanged.
