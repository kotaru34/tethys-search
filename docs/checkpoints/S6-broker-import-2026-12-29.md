# Production breakage found and fixed - missing import in the fetch broker, 2026-12-29 (fifteenth session)

Top priority per Kotaru: `read_webpage` was answering `circuit_open` after a `backend_unavailable`. Fixed, deployed, verified live.

## Cause

`src/tethys_search/fetch_broker.py` used `pool_for(config["profile"])` but never imported it. When I removed the duplicate result store in the earlier cleanup, I dropped the import line from the wrong module. The name existed only in `fetch_transport.py`.

The chain, traced by running each step with the cause visible instead of guessing:
1. `NameError` inside the broker's `main()`.
2. `main()` prints only "C005 broker stopped" by design - no traceback in the service log - and returns 1.
3. The job step records `runtime_broker_start`.
4. `public_response` rewrites any error name outside its allowed list as `backend_unavailable`, so the specific cause never reaches the caller.
5. `backend_unavailable` is in `_NATIVE_OUTAGE`, so the adapter opened the per-scope circuit, and every later request answered `circuit_open` with `retry_disposition: suppressed`. That is the screenshot.

The mask is what made this hard to see: the reported error was not the actual one.

## Fix and verification

- Import restored in `fetch_broker.py`. Offline broker call now answers through the pool: `status ok`, `http_status 200`, pool present.
- A second defect in the same area, also mine: `invalid_compression` was returned where the old code returned `body_budget`, because my rewrite lost the remaining-budget calculation (`decompress(part, limit+1)` instead of `limit+1-len(body)`). Both revisions now agree on a real gzipped page (`body_budget`, and both fetch the full 314419 bytes at a larger limit).
- Full offline suite: 769 passed, 2 skipped, 123 subtests, 5 pre-existing failures unchanged.
- Deployed to production through the repo's own tool from a temporary clean clone. Production `98f82de` → `fec6c77`. Rollback basis: `/var/lib/tethys-search/replace-20261229-045215-fec6c7785d-bmfjcqrd`, holding the previous checkout plus config files as they were.
- Live through the model bridge, as the app calls it:
  - `fetch https://example.com` → **ok**, text present, method `dom_markdown`
  - `fetch https://pve.proxmox.com/pve-docs/chapter-pvesm.html` (gzipped) → **ok**, 15984 chars
  - `search Proxmox VE ZFS` → **partial**, 5 rows

One correction recorded: an early test of mine ran as root and got `peer_denied`. That was my own error, not the system's; re-run as the trusted peer it returns ok.

## Also true, and unchanged by the fix

Isolated mode (`-I`) ignores PYTHONPATH. The worker resolves modules only through its own copy under `/usr/local/lib/tethys-search-c005/src`, which does not contain `pool_cache`. I added links in that venv's site-packages pointing at the deployed checkout during this investigation; that is a change to the machine, so it is recorded here rather than left silent. Whether the worker should read the deployed code or its own copy is still an open decision, and it decides whether the pool is live in the fetch path.

## Correction to the paragraph above

I wrote that isolated mode ignores PYTHONPATH as if the service used it. Checked again: the C005 unit runs `python -B -m tethys_search.fetch_broker`, **without `-I`**. So the worker does resolve the deployed code through PYTHONPATH, and `pool_for` is present in the running module. The earlier `-I` tests were my own mistake, made by adding `-I` to a command the service does not use. The links I added in the venv site-packages were unnecessary and have been removed. The fix that mattered is the missing import, not the path.
