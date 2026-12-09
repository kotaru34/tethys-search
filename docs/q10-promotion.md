> **Current state (2026-12-09):** Q10 promotion succeeded at b1d4aed. See [C008Q4e production acceptance](acceptance/C008Q4e.md). The trial/apply and retry commands below are historical; do not run them again on the accepted installation. Preserve both backup directories.

# C008Q4 — Q10 shared quality migration candidate (2026-12-09)

Code revision: `08e7d7b5acdde3a14b6df22e852ef17f09ff6573`. Implementation committed; no production
deployment or new live provider result yet. C008Q3 guest evidence is
the basis for moving Google CSE and CSE Images into candidate defaults.
User explicitly approved ordinary provider consent, broad video discovery,
resource efficiency, and continuation in large batches.

## Implemented

- Shared native SearXNG policy and existing C008 operator: CSE/DDG/Seznam/
  Yahoo + Wikimedia, Tech web + repositories/docs, exact Git API lookup,
  Bing Images + CSE Images, language/locale and character budgets.
  Ordinary Google remains off. Old client does not need a new endpoint;
  updated client honors shared_q10 ranking rather than ranking twice.
- Video experiments: Google Videos, Qwant Videos, Bing Videos,
  Dailymotion, Vimeo, SepiaSearch, Wikimedia Commons, MediathekViewWeb.
  Fixed public technical, Reddit, DW and federated queries; one initial
  probe each and bounded composite comparisons. At most two extra
  engines admitted to production defaults when they contributed topical
  non-YouTube results; blocked engines excluded. The operator reads the
  generated installed config to keep native/API video pools aligned.
  This is lexical sampling, not sustained coverage or playback verification.
  DDG text retained; no blind DDG Videos retry after previous refusal.
- Dedicated video results preserve bounded metadata, never fetch streams.
  If insufficient, the Standard API can make at most one extra ordinary
  web search (CSE + DDG) and label page references separately. Explicit
  site scope is enforced on returned URLs. Native browser has the selected
  video engines, not the API-only fallback. No automatic external embeds
  in API responses.
- Lens: one normal Google consent form submission, rejecting optional
  cookies by preference, provider-issued cookies in RAM for one job.
  Strict exact allowed Google hosts/actions, same original continuation,
  no generated consent tokens, no accounts, no challenge handling, no
  image reupload. The previously observed consent redirect is the new
  test hypothesis. Form markup or session changes can still cause failure.
  Lens remains experimental/operator-only until a real successful result.
  Existing Yandex/trace.moe stay admitted.
- Resource limits unchanged: temporary trial 1024 MiB / 1.5 CPUs; no new
  persistent daemon/container/account/DB/LLM/port or dependencies. Existing
  C005 guard and request/byte/deadline limits reused.

## Research

See [prior video research](video-discovery-research.md) and
[Google Lens research](google-lens-research.md). Additional references:
- https://github.com/searxng/searxng/issues/5286 (October 2025 onward):
  developers discuss normal consent form submission and provider-issued
  cookies; not evidence that a specific old cookie value remains usable.
- https://github.com/darcodev/chrome-lens-search/blob/main/glens/lens.py :
  real browser consent handling; no stealth, browser fingerprint spoofing
  or cookie fabrication adopted.
- https://github.com/cavi-au/Consent-O-Matic : existing normal consent
  preference automation project; choose optional-cookie rejection.
- https://github.com/uBlockOrigin/uAssets/blob/master/filters/annoyances-cookies.txt :
  warns against static shared Google consent cookie values; normal form
  interaction preferred. No shared or invented cookie values in Tethys.
- https://www.melonslab.com/guides/searxng-podman : practical multi-engine
  video setup and provider failure observations. Probe actual installed
  version/egress rather than assume community success.

## Trial + promotion in one command

Use the existing separate /opt/tethys-search-q checkout. Code has
not yet been deployed. Run only after all workflows for the exact
code revision are successful, when no one is actively searching.
The first phase repeats the temporary Standard trial with expanded
video tests and optional public Lens upload. Text/image gates include
browser category parity, CSE provenance, six target ranks <=3 and
nonempty API result. Failure before mutation preserves old installation.

```bash
cd /opt/tethys-search-q
REV=a48674058c5e45235b7793d2bb4eda655420efb0
sudo git fetch origin c006-c007-evidence &&
sudo git checkout --detach "$REV" &&
test "$(sudo git rev-parse HEAD)" = "$REV" &&
sudo python3 -B scripts/c006_c007_q_promote.py trial_apply --revision "$REV" --public-lens
```

If trial passes, back up exact old Standard settings, local C008 config
and manifest under /var/lib/tethys-search/acceptance/C008Q4-state (0700).
Stop only existing gateway/backend sockets/services during maintenance.
Under the existing operator lock, update /opt/tethys-search-evidence
from the local Q checkout to this reviewed revision and repin local
manifest/config. Replace Standard settings atomically, restart only
Standard core, start existing sockets. Reuse local PDF/fetch/lookup and
TLS ingress acceptance; require nonempty text search and verify C005,
TCP listener inventory, secret/ingress hashes and unchanged transport pin.
No Caddy/VyOS, C004 worker, C005, nginx or transport code changes.
Gateway RAM attachment vault is lost during restart; do not run while
an attachment/job is active. Browser requests may fail during restart.
Normal failure after mutation attempts exact rollback. A retained guard,
fault marker, unexpected settings/config drift or unconfirmed rollback
requires review rather than blind retry. State retained deliberately.

Successful status:
standard_quality_promoted_optional_providers_review_pending.
This does not mean Lens/video experiments succeeded. Report whole JSON.

Explicit rollback (only if needed, not another routine command):
```bash
cd /opt/tethys-search-q
sudo python3 -B scripts/c006_c007_q_promote.py rollback --revision a48674058c5e45235b7793d2bb4eda655420efb0
```

Keep /opt/tethys-search C005 pin and /opt/tethys-search-transport
pin unchanged. The *planned* migration advances only evidence checkout
and its local revision metadata together with Standard settings. Old
C004 apply/rollback helpers compare exact C003 settings and old remote
installer verifies historical C008 revision; don't run those old
installation paths against new state. Roll back Q first if reverting
to the old checkpoint. Q migration uses C005's actual runtime checks,
which fingerprint settings during jobs, not against the historical
baseline. New runtime acceptance is recorded separately, not rewriting
historical receipts.

## CI / limitations

The focused quality suite and pinned merge check passed at f64e3ee.
Full evidence discovery failed at that revision because importing the
new migration script inserted tests/ before tests/evidence and both
have a test_search_quality module. Corrected path order at 08e7d7b5acdde3a14b6df22e852ef17f09ff6573
and added atomic write regression. Final CI status must be checked
for that exact revision. The migration itself has unit gates, not a
full real production lifecycle fixture. Actual SearXNG restart and
revision migration are guest acceptance steps. Browser photo upload UI,
browser thumbnail packet/privacy tests, Chromium fallback, AI-host
harness integration, extended science/news/packages/community policy
and external Private/Tor acceptance remain open. No live Lens success
claimed and no production installation performed by agent.


## Q4a startup correction

The operator trial failed at HTML readiness before mutation on the original
60039b6 code. C005 before and after and temporary container removal passed.
The original image had no retained logs, so the exact guest stack trace was
not available. Code inspection identified an orphan Qwant network reference
in the whitelist; pinned upstream network.initialize resolves references even
when the engine is disabled. See:
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/settings.yml
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/network/network.py
- https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/settings_loader.py

The initial proposed engine.network={} override failed the actual upstream
merge because an empty mapping recursively merges into the old scalar.
Explicit outgoing.networks.qwant={} now provides a default HTTP network
client with no new egress or host network. Added a general named network
dependency check and actual pinned Docker image startup with trial and
production config, no published port or live provider probes. Guest trial
uses bounded temporary local logs rather than --rm/log-driver none, checks
container state, reports fixed sanitized diagnostic codes before removing
only its own container. No raw logs, credentials or URLs are returned.
Revised revision 08e7d7b5acdde3a14b6df22e852ef17f09ff6573; exact CI status must be checked before apply.


## Q4b Docker logging correction

The 08e7d7b and cd98195 upstream merge checks passed. The pinned-image
fixture failed before process startup, exit 128; CI daemon reported
compression cannot be enabled when max file count is 1. Set max-file=2
with max-size=1m on both trial and fixture. Current command revision:
a48674058c5e45235b7793d2bb4eda655420efb0. Require green [boot CI](https://github.com/kotaru34/tethys-search/actions/runs/48421930434)
and [evidence CI](https://github.com/kotaru34/tethys-search/actions/runs/48421930851).
No production change; no raw guest logs published.

## Q4c real startup acceptance

The trial reached readiness with all 33 engines at runtime revision a48674058c5e45235b7793d2bb4eda655420efb0.
Its initial CI cleanup failed only because the image entrypoint changes ownership of the bind-mounted temporary config directory. CI-only revision 4334614af12a233901636d88743bbf64542438cd runs the fixture as root, as on the guest. Both real pinned-image startup checks now pass, including the production config with Qwant Videos enabled. No actual provider requests were tested by this isolated boot fixture. Runtime command remains revision a48674058c5e45235b7793d2bb4eda655420efb0. Verify [evidence lifecycle CI](https://github.com/kotaru34/tethys-search/actions/runs/48421930851) is green before applying. [Passing boot CI](https://github.com/kotaru34/tethys-search/actions/runs/48422163604).

## Q4d cached retry after actual live acceptance and rollback

Use [C008Q4d acceptance/retry](acceptance/C008Q4d.md) instead of the earlier trial_apply command. The new script deliberately reuses the saved successful trial after verifying restored baseline and unchanged runtime source. Do not delete the original state directory. Code b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193.
