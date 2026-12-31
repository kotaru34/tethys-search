# The guard decides; it is not the client that made the request — 2026-12-29 (eighteenth session)

Branch fix/search-failure-resilience, tip 2ef3a46 at session start. Standard profile only.
English only. Rows are the deliverable; a status is not a result.

## The assumption that was corrected, and the evidence that corrected it

Earlier wording said: the filter is enforced at the point of request, and the request goes out
through the browser's own stack because that stack produces the fingerprint. What the code
actually did in `scripts/visual_probe.py` was answer **every** accepted request through the
injected session, including the top-level document. That contradicted its own sentence, and the
live measurement shows which part was wrong.

Same engine, same exit, same code path, same target, three settings in one process
(`scripts/rows_by_guard_setting.py`, `scripts/filter_without_route.py`):

| setting | google_serp | bing_visual | google_lens |
| --- | --- | --- | --- |
| nothing registered (browser's own stack) | rows 4-5 | rows 10 | 0, challenge |
| documents passed through, subresources answered | rows 1-3 | rows 10 | 0, challenge |
| every request answered through the injected path (what the code did) | 0 rows, challenge shell | rows 9 | 0, timeout |

The document answered by a different client loses the rows for Google. Passing the document
through keeps them. So the guard may decide about a request; it may not become the client that
made it. The rule text was right, the code was not. The corrected guard is in
`src/tethys_evidence/guard.py`, applied by `scripts/visual_probe.py`, tested offline
(`tests/evidence/test_guard.py`, 15 cases): a top-level document is passed, a subresource is
answered, a refused request is refused before anything is sent, and the resolver uses the same
session that produced the page.

The test that failed here was my own fixture, not the code: a zero-argument lambda inside
`type()` becomes a bound method, so `response.body()` raised and the handler aborted. The
duplicate `FilterAtRequestTests` block carried the old assumption and was removed; the pass
rule and the redirect rule are now asserted once, on the paths where each applies.

## Tunnel question, answered by measurement

Whether the worker can keep profile isolation and still be the client the provider sees:
`scripts/fingerprint_survives_tunnel.py`, three settings, same exit.

- A tunnel carries the browser's own TLS stack end to end: rows came back through the tunnel
  (1 row on observation 2) as well as directly. The fingerprint is not lost by the proxy.
- A plain HTTP proxy that fetches with its own client also produced rows (3 rows), because
  that client is the impersonated one — but it is a different client from the page's, so the
  same-session rule breaks: tokens resolved through it are not the same path.
- A connection decision can only be made from the host in the CONNECT line. Path rules are not
  claimed for a connection; `guard.connection_decision` takes the host only, and that is tested.
- My first tunnel result was a harness bug: the relay pumped one direction and stalled. Fixed
  with two directions; the second run is the recorded one.

## Rows, what is measured now

Through the corrected guard, on Yuki's exit: google_serp rows, bing_visual rows,
google_lens challenge. On the dev instance as the worker account, the same three settings gave:
google_serp rows through the pass-through guard, bing_visual rows, google_lens rows (52-53) —
so the earlier claim that Lens does not produce rows on the instance is corrected: it produces
rows when the document is made by the browser's own stack, and the run that produced nothing was
the one where the guard answered the document. That run is recorded in the earlier checkpoint and
is not deleted.

`p` for Lens stays unverified. No upload POST was captured: the page's file input is not part
of the kblob form on this build, and setting a file does not submit it. The kblob form carries
`imgurl`, `cbir`, `imageBin` as hidden fields; the page's own handler writes base64 into
`imageBin`. Submitting that form through the page's stack returned HTTP 500 with no token, as
the single-POST measurement did. The two-step sequence through the browser's own stack:
`POST /images/kblobtoken` returns 404 here and `POST /images/kblob` returns 500, so no token
and no session key were issued for that image. Bing rows are produced through the search-by-image
page with the image as a public URL, not through the upload form. That is the path that answers,
so it is the path that is used.

## Live measurement recorded through the ledger (S0 driver shape, executing path)

`scripts/s2_s5_rows_measure.py`, four observations per engine, Yuki's exit, written to
`/tmp/ledger-rows-yuki-exit.json`: google_serp 4 ok, bing_visual 0 rows (insufficient through
the upload form), google_lens 4 ok with 51-52 rows each. A widget that is present but not
answered is recorded as unsolved, not as solved; no widget was reached in these runs.
`fewer failed requests` is still not claimed: no controlled comparison against the earlier code
exists.

## Network condition at the time of writing

Name resolution on this host failed for several minutes (all engines, both hosts). Rows recorded
above are from before and after the outage; the observation runs during the outage are recorded
as failures, not as provider refusals. No conclusion about provider behaviour is drawn from
measurements taken while DNS was not resolving.

## Tests

Offline: `tests/evidence/test_guard.py` 15 passed; `tests/test_dev_service.py` 8 passed with the
pass rule asserted; `tests/evidence/test_visual_exec.py` 11 passed; `tests/test_bing_visual.py`
17; `tests/test_serp_and_visual.py` 5. Full offline suite: 789 passed, 2 skipped, 123 subtests,
5 pre-existing failures unchanged, one known collection error (test-module basename collision).

## Next, in order

1. Run the corrected guard live on the dev instance as the worker account through the listener,
   not through a script, and record rows there. The listener's guard is now the corrected one.
2. Lens on the instance is reported as working only when rows come back through the listener.
3. Resolve tokens through the same session the page used — the guard's resolver is now the same
   path; verify no second client is used in a live run.
4. S3 stale-claim recovery is still unobserved in a real interrupted run.
5. S8 profiles. "Fewer failed requests" stays unclaimed until a controlled comparison exists.

Restart hook: read this file plus `docs/yuki-working-instructions.md`.
