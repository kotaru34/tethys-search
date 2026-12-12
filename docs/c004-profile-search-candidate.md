# C004/C008 — restricted private profile search backend candidate

## Evidence and operator boundary

The operator excludes real-router fault injection. Read-only audit and live
profile baseline are documented in [profile review](c004-profile-review.md).
The separate [synthetic Linux XFRM CI](https://github.com/kotaru34/tethys-search/actions/runs/48912765934)
at 5a7b4d66e3e22551d3e5627a2bff7ee2debc9de4 passed all 11 checks:
encrypted roundtrip, missing SA/policy, route/mark loss, cleartext counters,
ordinary WAN positive control and continuity, cleanup. Actual router fault
and packet observation remain untested; no complete live configuration clone.
This evidence permits development of restricted profile admission, not
automatic admission or an absolute privacy guarantee.

## Candidate backend

New profile_search module implements explicit server-side admission (default
empty), a closed operation/field/category contract, existing C004 worker
engine pools and shared deterministic clearnet ranking. No extra LLM.
Standard is never a fallback. Only text search categories with engines
present in the accepted C004 keep-only inventory are offered by the compiler;
actual provider availability is not guaranteed. Standard and wiki, git,
tech, science, news and community use at most three engines per call.
No video/image/packages/market, quick lookup, fetch, PDF, reverse image,
onion-index query or cache in this candidate. Onion transport remains
independently observed; dedicated onion result policy is a separate step.

The root transport calls the selected installed root-only worker veth IPv4
endpoint (existing C004 config), with an ordinary fixed POST /search,
no environment proxy, redirects, provider credential or subprocess argv
containing the query. It checks accepted runtime and worker identity before
and after, bounds body and reply, and has no Standard connector. Caller must
hold accepted C005 lock and outer operator deadline. Normalization removes
foreign engines and unsafe/literal/local/onion references, adds explicit
profile provenance, and preserves failure/partial status. No auto retry.

## Deployment boundary

This module is an unconnected implementation candidate: no production
gateway, operator dispatch, native schema, registry, config or runtime pin
has changed. Tests cover explicit admission, endpoint choice, no retry,
foreign/malformed result denial, bounds, drift and rejected operations.
Require exact CI, then integrate the model role and operator dispatch with a
separate reviewed migration/rollback, keep family and consent routes
Standard-only, isolate caches, and make unsupported profile operations
explicit in native descriptions. Actual client profile mismatch must be
rejected rather than relabelled. The real router must not be changed.

Update: opt-in wiring is now implemented in the separate [gateway candidate](c004-profile-gateway.md); the production configuration is unchanged.
