# C010 — operational handoff draft (not final acceptance)

As of 2026-12-10. This is a sanitized operator runbook, not a declaration
that C003-C009 have all passed. Current state must be verified before any
live action. Do not fetch into or update a running runtime checkout.

## Version lock and ownership

| Runtime or candidate | Exact revision | Evidence / state |
| --- | --- | --- |
| Standard Evidence | 79bc5297caf1f2a5d30fef01f11b875c846bd562 | Q20 paired trial 9/9; live local 13/13, TLS 14/14; Sentinel #143 |
| C005 | 2033cf64f69c7539de44d2ae2ffe95d45263629e | Q14R coordinated runtime, Q20 postflight retained |
| Remote transport | 317d8e3afda30cc84d63066b1d4da2f4bd2940d7 | Accepted, unchanged in Q20 |
| Native Open WebUI retry | 89d9b49f9014283d3b87e78ace680db5e3d3ec10 | Exact CI 2/2; not applied |
| Q21R audit | 67e9493f6d546f957f2d3d935931d8b84840572d | Exact CI 3/3; no guest audit |
| Q21S audit | 854c20b86e3e17b2e1e157eeff20a721b28af1b8 | Hardened candidate; require exact CI and live receipt |

Keep operator-maintained host inventory, service credentials, TLS key
material, private network details and actual chat data outside Git.
One Search VM, no additional model, database or persistent service.
The native tool is the primary integration; MCP is not required for Yuki.

## Next live work — independently authorized operator procedure

Q21S exact-pin CI is green (327 tests). Q22 `4ccf0109ab97ab48675c526a99482be7353c034d` is a CI-only extension and passed both triggered workflows, including all 18 real TLS fixture checks. It is not a new deployment pin. On issue #144 the relay successfully executed read-only requests, but both root-owned candidate checkout probes using `sudo -n` failed because sudo required a password. Do not relax ownership, add a global safe.directory exception, or grant broad sudo. Use the already documented operator procedure when authorization is unavailable.


These are the existing reviewed candidate scripts, not a new remote
execution channel. Prefer an authorized Sentinel session where command
submission is available. If unavailable, the operator may run the
normal revision-pinned commands interactively on the respective host.
Do not post credentials or raw application logs. Stop at any failure;
review the sanitized JSON receipt before advancing. No sudo policy
changes, new network paths or weakening of protections.

### Core: inspect and apply existing native tool

Only after [Native CI](https://github.com/kotaru34/tethys-search/actions/runs/48648540855)
and [Offline CI](https://github.com/kotaru34/tethys-search/actions/runs/48648540871)
are checked for this exact revision. The separate candidate checkout
must already exist, be clean, and contain the reviewed history.

```bash
cd /opt/tethys-search-native-q19 &&
REV=89d9b49f9014283d3b87e78ace680db5e3d3ec10 &&
sudo git fetch origin q19-native-upgrade &&
sudo git checkout --detach "$REV" &&
test "$(sudo git rev-parse HEAD)" = "$REV" &&
sudo /usr/bin/python3 -B scripts/c006_c007_owui_update.py inspect --revision "$REV" &&
sudo /usr/bin/python3 -B scripts/c006_c007_owui_update.py apply --revision "$REV"
```

The previous smoke stopped before registry mutation. The exact prior
source was matched only after reproducing the upstream editor's Black
formatting. The retry accepts attributed ambiguous lookup results, but
not lead-only responses. Inspect and apply retain existing owner, ACL,
valves, other tools and model configuration; no container restart.
Inspect must succeed before apply; apply repeats its own gates.
Review the receipt before claiming update. Rollback uses the same
script and exact revision with action rollback, and must refuse drift.
Do not run rollback merely to demonstrate it on the live service.

### Search: audit retained backups and cache

Use Q21S only after all three exact-pin CI workflows are green:
[Offline](https://github.com/kotaru34/tethys-search/actions/runs/48657102237),
[Quality](https://github.com/kotaru34/tethys-search/actions/runs/48657102348),
[Evidence](https://github.com/kotaru34/tethys-search/actions/runs/48657102230).
The candidate checkout is separate from all installed checkouts.

```bash
cd /opt/tethys-search-q &&
REV=854c20b86e3e17b2e1e157eeff20a721b28af1b8 &&
sudo git fetch origin q21-resilience-audit &&
sudo git checkout --detach "$REV" &&
test "$(sudo git rev-parse HEAD)" = "$REV" &&
sudo /usr/bin/python3 -B scripts/c006_c007_q21_batch.py --revision "$REV" --part backup &&
sudo /usr/bin/python3 -B scripts/c006_c007_q21_batch.py --revision "$REV" --part cache
```

Successful process exit is not final acceptance. Review both receipts,
exact revision, all expected true checks, six verified/restored bundles,
twelve cache hits with concurrency four, unchanged quota/evidence/status,
positive non-increasing TTL, and resource samples before/after. The backup
part uses scratch only; no live restore. The cache part is local IPC;
not a sustained provider load test or live HTTPS throughput benchmark.
If the warm result cannot be cached, stop without retrying the provider.
Do not promote the audit checkout as an Evidence runtime.

## Acceptance boundary

| Area | Evidence already obtained | Still open |
| --- | --- | --- |
| Standard retrieval | Q20 local/TLS, paired compactness and rank comparison; operator browser tests | Wider live relevance, multilingual and concurrent family/AI workload |
| Fetch / PDF | Q14R and Q20 live fetch/OCR; sandbox and SSRF fixtures | External private/Tor gates, broader live workload |
| Visual | Public fixture and historical operator tests | Lens refusal, broader relevance and actual browser attachment/privacy coverage |
| Native | Existing installed tool; exact editor-format match; previous smoke stopped before mutation | Retry receipt, real Yuki chat call/attachment verification |
| Backup | Q14 incident rollback; CI scratch restore | Six live retained backups; VM-level restore not performed |
| Cache / resources | CI hot-cache isolation; Q20 live single cache hit | Q21S bounded burst; separate end-to-end TLS and family/AI load |
| Private / Tor | C004 local exit, fail-closed and recovery evidence | Operator-controlled upstream tunnel loss, capture, reboot/onion coverage, authenticated admission |
| Handoff | Pinned revisions and historical runbooks | Final live receipts, remaining limitations and operator-owned PVE backup/power |

Do not treat untested rows as passed. See CHECKPOINT.md and the dated
acceptance docs for history. No private/Tor user payload admission based
on this handoff. No external tunnel disruption or production reboot
without explicit operator authorization. No automatic provider expansion,
paid account, credentials export, or inference/memory changes.

## Routine incident handling

First determine the affected component and preserve existing receipts.
Inspect the running pinned revision and compare against its manifest.
Do not blindly reapply an old migration or delete retained backups.
A failed candidate gate requires diagnosis and a new reviewed fix.
Provider refusal is distinct from transport or parser failure; no
cross-profile fallback or repeated rejected requests. Rollback must
use the owning checkpoint's exact procedure and verify postflight
invariants. See [Q20](q20-compact-lookup.md), [Q21](q21-resilience-audit.md),
[C005](c005-fetch.md), [C004](c004-ipv4-profiles.md), and
[transport](c008-remote-transport.md).
