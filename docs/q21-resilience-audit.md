# C009Q21 candidate

Read-only verification of the six retained Q14 through Q20 migration backups,
exact hash and revision inventory, private ownership/modes, original archived
fault marker, scratch-only byte-for-byte restoration, and cleanup. This is
not a live service/VM restore; never restore historical configuration into
running production for a routine audit. Q14 emergency rollback is separate
actual evidence.

Second part warms one fixed public lookup then issues twelve same-chat cached
calls at concurrency four; verify unchanged evidence, original retrieval
timestamp, quota and no new upstream lookup. Record elapsed time and aggregate
memory/disk/PSI before/after. No sustained upstream load, new providers,
services, routes or configuration changes. Requires accepted Q20 production,
exact-pin CI and authenticated guest receipt. If warm result cannot be cached,
stop rather than repeat external requests.

## Q21R self-contained restore rehearsal
Code review found that the original scratch restore copied hashed payload files but omitted metadata.json, making the scratch directory impossible to reopen as a valid backup. The revised pure file audit restores metadata too, reopens the scratch bundle with the same verifier, and compares every byte. Includes legacy module layout, corruption and symlink rejection regression tests. Reports completed bundle counts incrementally and identifies the failing bundle without revealing paths or contents. This remains a scratch-only rehearsal, not a live service restore. No guest acceptance claimed.

The offline dispatcher regression now also exercises twelve concurrent hot-cache reads (three groups of four) for each successful, partial and ambiguous retrieval. It holds the backend lock to simulate another in-flight operation; verifies cache reads still succeed without another backend call, preserves retrieval timestamp and quota, checks isolation and refresh behavior, and mutates one returned copy to verify snapshot independence. This is a deterministic application-level test, not a live HTTPS, performance or upstream concurrency measurement.

## Exact CI receipt, 2026-12-10
Candidate `67e9493f6d546f957f2d3d935931d8b84840572d` passed [Offline](https://github.com/kotaru34/tethys-search/actions/runs/48655349045), [Quality](https://github.com/kotaru34/tethys-search/actions/runs/48655349049), and [Evidence](https://github.com/kotaru34/tethys-search/actions/runs/48655349089). Evidence job log confirms 325 tests and individual new backup/cache tests passed. The isolated systemd worker, peer credential, TLS and installation/rollback fixtures passed in CI. Issue #144 had authenticated grants but no execution requests submitted; production backup and cache burst acceptance remain unmeasured. No host mutation.

## Q21S — bounded audit correction, CI and live review pending

The private backup reader now opens with O_NONBLOCK in addition to
O_NOFOLLOW, so a FIFO cannot stall the audit before the regular-file
check. Historical auxiliary revision metadata is checked against the
reviewed C005 pins and corresponding Git objects, including the legacy
Q14/Q14R new_revision field. Q17 deliberately has no C005 metadata
field in its original writer. The scratch restore uses the same
metadata verification. New regressions exercise FIFO refusal and
auxiliary revision mismatch before writing scratch data.

The live cache test now starts each group of four using a bounded
thread barrier, requires an actual fresh warm result with a retrieval
timestamp, checks unchanged status and valid remaining TTL in addition
to existing evidence/quota checks. This is still a bounded local IPC
cache test, not remote TLS load testing. No installed checkout or
service changed. Require exact-pin CI and authenticated guest evidence.

## Q21S exact CI receipt

Revision `854c20b86e3e17b2e1e157eeff20a721b28af1b8` passed [Offline](https://github.com/kotaru34/tethys-search/actions/runs/48657102237), [Quality](https://github.com/kotaru34/tethys-search/actions/runs/48657102348), and [Evidence](https://github.com/kotaru34/tethys-search/actions/runs/48657102230). Evidence log confirms 327 tests, including FIFO and auxiliary revision regressions, and successful systemd, Unix peer, TLS and local/remote install/rollback fixtures. This is CI evidence only. No new guest execution or live acceptance recorded.

## Q24 — sampled resource audit candidate

The Q21 cache workload previously captured only before/after aggregate guest state. Q24 adds a bounded 500 ms sampler (at most 800 observations) for the duration of the same single warm request and 12 cached calls. It reports observed minimum available RAM/free swap/free disk, maximum sampled PSI avg10, weighted mean and sampled peak aggregate CPU busy/iowait from Linux counters without double-counting guest ticks. It retains no sample series, process identifiers or query payloads. An incomplete/capped sampler is explicitly identified; failed work still returns sampling diagnostics. This is sampled guest-wide telemetry, not instantaneous peak or per-service attribution. No new service, upstream call or production component change. Require exact CI and live review.
