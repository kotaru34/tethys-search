# S1 independence flag, 2026-12-28 (ninth session)

Branch fix/search-failure-resilience. Offline only: no network was sent for this part. Standard profile.

## What was wrong

The independence rule existed only as a side effect. `general_gate` required two names from a set that happened to exclude Yahoo, so Bing+Yahoo was refused for the right result and the wrong reason. Nothing in the code stated that Yahoo answers come from the Bing index, so the same two names could satisfy the gate under a different set, and an unlisted engine was treated as neither proxy nor independent.

## What is now data

`INDEPENDENCE_GROUP` maps each engine to the group it actually belongs to: bing and yahoo share one group. `distinct_groups` counts sources by group, so two engines from one group count once and a gate cannot be satisfied by agreeing with itself. An engine not in the table is counted as its own group, never as a proxy for another.

Behaviour for the tested cases is unchanged; the reason is now stated and testable.

Tests: `tests/test_search_quality.py` - the existing Yahoo/Bing assertion still passes, plus three new offline cases: the flag itself, one group counted once, and an unlisted engine not treated as a proxy. 10 pass in that file. The file where I first put these tests was wrong - it does not import the module - and I moved them.

## S1 status

Engine membership against the upstream version is already verified by `scripts/upstream_candidate.py` (image revision and digest checked, not assumed) with tests passing. Live proof per engine exists in `docs/checkpoints/S0-instance-2026-12-28.md`. Parser quality stays separate from access success - that separation is what `shape.py` enforces. S1 is complete as scoped.

## Not claimed

One run cannot support the project goal "fewer failed search or page-read requests". See the final checkpoint for what was measured and what is still open.
