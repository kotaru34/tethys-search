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
