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

## Rules added for the next chat (twelfth session, before handoff)

Kotaru: investigate, research and develop is Yuki's task; web search was never used and must be. The deliverable is a working result — a correct refusal is not one. Added as rules 10 and 11 in `docs/yuki-working-instructions.md`.

## What was researched, not assumed

Web search on the two open mechanisms:
- `PLAYWRIGHT_BROWSERS_PATH` is the variable that controls where Playwright looks for browser binaries; for an offline runner the accepted pattern is to install browsers once on a machine with network and copy that directory, or set `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD` and supply the binary separately. So no download is required on the dev host if the existing `/usr/bin/chromium` is used through `connect_over_cdp` or an explicit `executable_path`. **Not yet executed** — this is the plan, not a proven run.
- The Bing upload endpoint the page itself uses is `POST /images/kblob?iss=sbiupload&FORM=SBIIRP`, then `POST /images/api/custom/knowledge` with a `knowledgeRequest` part. Captured from a real request, not from documentation. My `visual_exec` builds the multipart correctly (binary part, `imageBin`, `cbir=sbi`) but posts it to `/images/search`, which is the wrong endpoint — that is why the token was not issued on my exit.

The field names in `bing_visual.py` are correct as measured earlier; the URL is what is wrong. `lens.py` uses field `p`, which was never verified against a real captured request — the Lens page showed no file input on this build, so nothing was captured. That is still unverified.

## Open, in order for the next chat

1. Point the Bing upload at `/images/kblob` as the page does, then read the state the response issues. Test offline with the captured shape, then live.
2. Capture the real Lens form request (field name and endpoint) from a page that has the input; if no page provides it, treat `p` as unverified and fix it from evidence.
3. Use the existing Chromium binary on the dev host through `connect_over_cdp` or `executable_path`, so no browser download is added there.
4. Wire `visual_exec` into the worker path, keeping profile isolation and the offline broker guard.
5. A result must be rows, not a status. Until both providers return rows, this stage is not complete.

Known state at handoff: tips `88be289` (executing path + this checkpoint) and the instruction rules commit, pushed, dev instance synced. Offline tests 13 pass; full suite 5 pre-existing failures unchanged. camoucat is installed in the worker venv on the dev host, no browser binary present there. The dev listener on 32800 was stopped.
