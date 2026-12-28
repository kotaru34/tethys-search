# Project state at the end of the ninth session, 2026-12-28 (tenth session)

Branch fix/search-failure-resilience. Local clone /home/kotaru/tethys-search-work, dev instance /opt/tethys-search-dev at the same tip. Production untouched throughout. English only. Checkpoints written at every stage boundary.

## Stages S0-S8, as they stand

| Stage | State | Proof |
|---|---|---|
| S0 ledger | done | Outcome, path and challenge state kept separate; counts only, no provider text. Tests pass. |
| S1 engine expansion | done as scoped | Membership verified against the upstream image revision and digest, not assumed. Independence is now stated as data (`INDEPENDENCE_GROUP`, `distinct_groups`) instead of a side effect of set membership. Parser quality stays separate from access success. |
| S2 SERP page as primary source | done, live-confirmed | Plain read returns a shell with no result blocks; an executed page returns blocks as opaque tokens. Row counts vary with lazy render, so render state is recorded, never assumed. |
| S3 warm session | done, plus stale-claim recovery | Bounded: one session per profile, idle/reuse/age ceilings, stable identity per profile, cookies per profile only, session id as ledger key. Recovery rule now written: the claim records when it was taken and is cleared only past a ceiling derived from the age ceiling. |
| S4 pass or solve, never disable | not violated, and not needed on this exit | Measured now on my own exit: the plain path delivered a page with no challenge form and no widget; nothing is disabled because a provider complained. Google, previously refused, is loaded for controlled probes and served through the executing path. The earlier "checkbox present" reading was a substring match on the HTML, not a widget - corrected here. No widget solver exists, so none is claimed. |
| S5 Yandex removal | complete | Contract, normalizer, transport, UI, adapter description, runtime lists, fixtures and tests changed together. Dead association path deleted after verifying no remaining provider can produce it. Text lane: Yandex was never installed on the isolated workers, so nothing to remove. |
| S6 cache and pooling | complete as scoped | Result reuse stays same-chat (decided by Kotaru); the duplicate result store and an unreachable ledger branch were removed as dead code. Connection pool per profile, bounded, same-origin only, reused only at a known message boundary. Live on the instance: first request 181 ms, next on the same origin 12-13 ms, reuse counter incremented, one connection opened for three requests. |
| S7 cause-gated escalation | done | Gate separated from session state; escalation only for an executable gate. One self-correction preserved: cause labels from single observations were withdrawn. |
| S8 re-admit private and tor | permitted by its own condition and applied for pooling | Proven on standard first, so pool scope now includes private and tor. Isolation unchanged: a connection made on one exit is never reused on another. Nothing else about private/tor behaviour was changed or claimed. |

## The project goal, measured

Faster: connection reuse measured on the instance, same code path, 181 ms to 12-13 ms on a second request to the same origin.
More useful results: rows come from the path that actually produced them - executed pages with tokens resolved through an injectable resolver, never guessed.
Yandex: removed for both text and reverse image.
Fewer failed requests: **not claimed as an improvement.** The instance run in this session gave brave 6 ok / 3 rate_limited against 4 ok / 5 rate_limited earlier, and Google 7 access_denied in both. That is a different time on the same instance, not a controlled comparison against the earlier code, so no reduction in failures can be attributed to this work.

The no-compromise rule holds: no engine is disabled because a provider complained.

## Still open

1. Live confirmation of widget solving is impossible right now because no widget is presented on this exit. If one appears, it must be solved and proven, not worked around by disabling the engine.
2. Stale claim recovery is a rule about file state; it has not been observed in a real interrupted run on the instance.
3. Four pre-existing offline failures (gateway_ipc x2, profile_search_candidate, q14_migration x2) and the test-module basename collision. On the instance, twelve environment-dependent failures occur identically at pre-work tips, so nothing was introduced.
4. The browser test for the integrated UI cannot run here; its fixture was updated but not executed.
