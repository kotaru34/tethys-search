# Executing path for Google Lens and Bing Visual, 2026-12-29 (eleventh session)

Branch fix/search-failure-resilience. Standard profile only. Production untouched.

## What was asked and what the honest answer is

Kotaru wants a working result from the UI, not a prediction. The UI answers through the C005 worker, which is HTTP-only by design: no JS, no widget, no navigation. That is why it reports `visual_schema_changed` (nothing parseable) and `provider_text_search_redirect` (the upload produced no visual state). Both are correct reports, not parser bugs.

Rows appear only on an executed page, and the executed page must be the same session that produced it. A resolver on a different exit is not this path.

## Implemented

`src/tethys_evidence/visual_exec.py`:
- binary part upload, not an encoded string field (measured: string field 400, binary part is what the page sends);
- state read from what the provider returned, never constructed;
- the row selector awaited before reading, because rows render lazily — a read at navigation time sees none, and a fixed sleep is not enough;
- resolver resolves through the same session; an unresolvable token stays an unresolved hint, never a guess;
- `body_of`/`url_of` accept one session shape (requests-style or browser request API), so the same session is used for the image, the upload and the token;
- a provider outside these paths is refused before any request; pages are closed after each execution.

Offline tests `tests/evidence/test_visual_exec.py`: 13 pass. No browser, no network. Three of my own assertions were wrong before being fixed — a fixture that didn't match the class shapes the parsers observe, `bcid=` vs `bcid_`, and an index on the wrong tuple. Those were test errors, not code errors.

Full offline suite: 101 passed in the affected groups (fetch + evidence + pool + boundary), 5 pre-existing failures unchanged.

## Live, measured on my own path today

- Bing, browser form + same session resolver: **ok, 1 row** — works.
- Bing, hand-built multipart through a separate client: token not issued, unavailable.
- Lens, upload through a separate client: **HTTP 500**, no state.
- Lens browser page today: **no file input present**, so the form path is not available on this build.
- Earlier in this project, an executed Lens page produced 60 rows (51 after resolution) in 2 of 3 observations. That was through a full browser session, not a mixed client. A count is not claimed from one run; result counts vary with lazy render.
- One earlier "59 rows" run used an identity resolver, so those were unresolved tokens, not a working result. Recorded here so it is not read as proof.

So: Bing Visual works through the browser form with same-session resolution. Lens is not reproducible as working on this exit today; the request is refused at upload through a non-browser client. I am not claiming either beyond what happened.

## To make it work in the UI

The worker's runtime now has camoucat installed (`/usr/local/lib/tethys-search-c005/venv`), and I verified route interception can keep the browser served only through the existing Unix broker, which is what preserves profile isolation. What is still missing is the browser binary on that host — camoucat resolves no cached path there, so it would download one on first use. I did not install binaries without asking.

The path itself has not yet been wired into `visual_upload`; the offline module is correct, but no live run through the UI can show results until the worker is allowed an executing path.

Restart hook: read this file plus `docs/yuki-working-instructions.md`. Open items: camoucat binary on the dev host, wiring `visual_exec` into the worker path, and the S3 stale-lock recovery never observed in a real interrupted run.
