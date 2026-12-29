# S3 stale claim recovery, observed in a real interrupted run — 2026-12-29 (eighteenth session)

Standard profile only. English only. Nothing was assumed here; each claim below is from a run.

## What was claimed before and what a real run showed

The rule was written correctly: a claim records when it was taken, blocks inside the ceiling,
and is cleared only past it. The recovery had never been produced by a real interrupted run, so
the open item said exactly that.

A real run was made: one process takes the claim for the standard profile and is killed before
it releases (exit -9). The claim's age was readable, the claim blocked before the ceiling, and
after the ceiling it was taken and the dead owner could no longer release it. That closes the
item; the earlier statement is kept, not deleted.

## The bug the race exposed, and the correction

The code cleared a stale claim with `Path.unlink()` and then re-created it. Two reclaimers
were run against the same stale claim. Both returned True.

That is not a race in the file system; it is the wrong shape of operation. `unlink` carries no
exclusivity, and the removal was not tied to the claim that had been judged stale, so a
reclaimer could remove a claim another reclaimer had already installed. Two owners, one file.

Corrected: the takeover is claimed exclusively by creating a takeover marker, and the claim is
removed only if it is still the exact claim that was judged stale. Whoever cannot create the
marker, or finds a different claim, is refused and launches nothing.

Verified twice:
- threads in one process, three reclaimers against one stale claim: one holder, two refused;
- three separate processes, same stale claim: one winner, two refused, and the final file
  carried the winner with age 0.0.

The declared ceiling is unchanged: `STALE_CLAIM_SECONDS = MAX_AGE_SECONDS + 60` = 3660. A
shorter value is used only as an observer argument (`stale=`) so the recovery is reachable
inside one observation; the declared value is asserted separately, and the code path is the
same. That is stated rather than hidden.

## Tests

`tests/fetch/test_s3_interrupted_run.py`, 4 cases: a real killed run leaves a claim that is
recovered; the declared ceiling is the one used when no observer sets it; two real threads
reclaiming one stale claim produce one holder; a claim taken over is not released by the old
owner. `tests/fetch/test_s3_warm_session.py` 16 unchanged cases pass with the corrected
function, including the deterministic race and the unreadable-age rule.

Full offline suite with the new conftest: 792 passed, 2 skipped, 123 subtests, 5 pre-existing
failures unchanged. The suite previously needed `src` on the path through the environment;
`conftest.py` now adds `src` and `scripts`, so the run does not depend on shell state.

## Open

1. The corrected guard must be run live through the listener as the worker account, not through a
   script, and rows recorded there.
2. Network on both hosts was down for name resolution during part of this session; live results
   from that window are not treated as provider behaviour.
3. "Fewer failed requests" remains unclaimed: no controlled comparison against the earlier code.

Restart hook: read this file plus `docs/yuki-working-instructions.md`.
