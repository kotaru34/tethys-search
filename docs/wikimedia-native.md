# C002W2 — native Wikimedia correction

## C002W operator evidence

Operator supplied receipt at 22:11:19 UTC on 2026-12-05, revision c06bc55de03115bb610ac329f0a6b5b36e71a196. Offline tests passed. Wikipedia migration failed with RuntimeError and rollback restored the previous configuration. The previous runner failed to record the exact failed substage or relevant startup log classes, so the exact cause of that migration failure is not established. Chromium 156.0.8078.129 installed; ordinary headless Google search showed challenge (1926 ms); DuckDuckGo yielded zero recognized organic results (2091 ms). Neither is accepted. DDG result detection may undercount dynamic markup; it is not proof of provider denial. Operator receipt not independently retrieved in this turn.

## Actual cause of missing native Wikipedia and Wikidata

Inspected files from the exact upstream SearXNG revision e734a72f5 through GitHub. Both native engines explicitly check general.contact_url in setup and return false without it. The stock setting is false; our original template did not provide it. Engine loader does not register failed engines. This explains the original missing engines; it is distinct from the failed MediaWiki migration.

Sources:
- https://github.com/searxng/searxng/blob/e734a72f5/searx/engines/wikipedia.py
- https://github.com/searxng/searxng/blob/e734a72f5/searx/engines/wikidata.py
- https://github.com/searxng/searxng/blob/e734a72f5/searx/engines/__init__.py
- https://github.com/searxng/searxng/blob/e734a72f5/searx/settings.yml
- https://github.com/searxng/searxng/blob/e734a72f5/searx/settings_defaults.py

Candidate retains the native modules, sets the public project issue tracker as contact URL (no personal contact data), and enables native list and infobox output. Other provider settings unchanged. No new packages, no alternate browser, no new proxy or external listener. Native Wikipedia is a title/summary lookup, not full-text general web search; a distinct MediaWiki full-text adapter may be added after native acceptance rather than overriding the stock engine.

## Apply and verify

Use the approved revision-pinned scripts/wikimedia_native.py apply. It checks all offline regressions and accepted baseline, records redacted counts of known startup errors before and after the migration, checks actual engine inventory and English/German Wikipedia list results with provenance and host validation, checks general search, secret and pinned image/ports, and separately records Wikidata result health. On a failed migration, reports precise stage and error class and restores known old settings, with explicit rollback status. Receipt /var/lib/tethys-search/acceptance/C002W2.json. Agent runs scripts/wikimedia_native.py verify without sudo. Six new offline tests, 34 total, not yet executed at preparation. No Google/DDG repair claimed and no new targeted probe to the challenged engines in this step.

## Google and DDG

Do not repeatedly issue failing queries or attempt to defeat anti-bot controls. Google headless challenge is a real observation; DDG zero results is inconclusive. An ordinary interactive browser from the same server egress may establish whether a provider offers a human verification flow; SearXNG's upstream documentation describes operator-performed verification (https://docs.searxng.org/admin/answer-captcha.html). This is not a permanent guarantee or automation approach. Use official supported access when available and record remaining provider restrictions. Do not equate aggregate search success with the required Google/DDG acceptance. C002Q remains open; C003 waits.

## C002W2 follow-up: individual query isolation

Operator receipt from e6c44171cbbddf9782573cab713e4e3a7e967ecd: native Wikipedia and Wikidata loaded; Wikipedia English probe yielded one genuine result and one infobox but two unresponsive engines; rollback restored baseline. Offline tests passed. Baseline logs confirmed missing Wikimedia contact markers. Pinned upstream webadapter.py parse_generic explicitly adds category engines to the explicit engines list, so the former request sent both Wikipedia and default general engines. Individual probes now omit categories and separately count foreign result/error provenance. The actual engine names of the two prior errors were not retained, so their identities are unverified. Corrected both Wikimedia and generic quality query builders. Added three regression tests (37 total expected). New tests and isolated live queries not yet executed. Reapply scripts/wikimedia_native.py apply at the new approved revision; independent verify remains required. No Google/DDG repair claimed. C002Q remains open.

Source: https://github.com/searxng/searxng/blob/e734a72f5/searx/webadapter.py

## 2026-12-06 — offline fixture correction

Operator receipt at f2fc798ca23a5762b7d890bd64cd24239e2dfb04 reports failed offline tests and rollback not_modified; no runtime configuration was changed. Static inspection identified an old mixed-provider fixture expecting status ok despite the newly strict foreign-provider rejection. Corrected its expectation to failed and added a separate isolated valid+spoof-host fixture. No weakening of engine isolation. The exact failing test name was not retained in the old receipt. Added scripts/offline_check.py, returning structured counts and bounded failing test IDs; migration now records its summary even if the gate fails. GitHub Actions offline workflow added (read-only permissions, pinned checkout), expected suite 38 tests. No live acceptance claimed. Reapply wikimedia_native.py only at the approved revision. Google/DDG remain unresolved and C002Q remains open.
