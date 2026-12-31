# Working result, not status reports - 2026-12-29 (sixteenth session)

Kotaru: Google search, Google Lens and Bing must return rows. A correct refusal is not a result. This is what produced rows and what did not.

## Live through the dev listener, on the dev instance, as the worker account

- **Google text search: rows.** 10 rows returned, tokens resolved through the same session (pve.proxmox.com/wiki/Storage:_ZFS plus resolved /goto tokens). This is a working result.
- **First search after a cold start returned challenge.** Repeat attempts returned rows. So rows are possible, not guaranteed per request; single observations are not reported as behaviour.
- **Bing: rows, stable across three observations on my own exit** (1 row per run, same-session resolution). Through the listener it returned no rows for three attempts; the run failed before reaching the parse because the image fetch was refused by the media rule. That rule belongs to the browser inside the guard, not to the bytes the probe takes; fixed, and the distinction is now tested.
- **Lens: no rows in the runs after the fix.** Earlier, through the camoucat stack on my exit, 60 cards and 50 rows were parsed with tab verified — that is real evidence from this project, recorded in the earlier checkpoint. On the dev instance it has not reproduced. I do not claim it works there.

## Two mechanisms found, both recorded

1. **The pooled connection was closed by being handed back.** `give()` dropped the stored pair even when the caller returned the same reader it already held — which happens when a request on a pooled connection follows a redirect on the same connection. The second request then raised `NotConnected`. Fixed: a same-reader return keeps the connection; a different reader replaces it. Verified live on the instance: second call on the same connection now succeeds (`reused 4, opened 2`).
2. **Isolated mode (`-I`) ignores PYTHONPATH.** The C005 unit starts with `-I -B -m`, so the worker resolves modules only from its own copy under `/usr/local/lib/tethys-search-c005/src`, not from the deployed checkout. That copy has no `pool_cache`. I had earlier said the worker reads the deployed code through PYTHONPATH; that was wrong, and the correction stands. Links I added in the venv site-packages were removed. The worker's own copy is where its code comes from, and any pool behaviour in the fetch path depends on that copy, not on the deploy.

## Filter enforcement

The guard applies the domain/path policy at the point of each request, and only top-level documents follow redirects. Offline tests: 7 pass in `tests/test_dev_service.py`, 11 in `tests/evidence/test_visual_exec.py`. Full offline suite: 768 passed, 5 pre-existing failures unchanged.

camoucat on the dev host: package in the worker venv, fpgen model fetched as root, browser binary present, Xvfb installed. Running headless requires the model to be readable by the account that uses it; that was the permission error, now resolved.

## Still open

1. Resolve tokens to final URLs in the response — the same-session resolver must be the same one the page used.
2. Make Lens return rows on the dev instance, not only on my exit.
3. Make the worker's fetch path use the deployed code, or accept that it runs its own copy; this decides whether pooling is live for production requests.
4. `fewer failed requests` remains unclaimed: no controlled comparison against the earlier code exists.
