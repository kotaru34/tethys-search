# C008 local gateway candidate

Scope: existing Search VM, separate reviewed /opt/tethys-search-evidence checkout.
Accepted C005 checkout stays at adcd6be9f94a769874615bc0720a886d76264f90.
No new TCP port, Caddy/nginx configuration, database, external account, paid API,
or change to C005/nftables is installed by this candidate.

## Architecture and trust boundaries

- Trusted application/model bridge supplies authenticated user/chat identity
  independently of the LLM's tool arguments. A separate trusted user-facing
  consent bridge handles attachment_add, attachment_grant, attachment_remove.
  Model peer cannot perform those actions, consent peer cannot execute tools.
- Both use a bounded, one-request-per-connection Unix stream protocol
  (4-byte big-endian size followed by UTF-8 JSON, 12 MiB request, 256 KiB
  gateway response). Linux SO_PEERCRED checks service UID before reading.
  Duplicate JSON keys, invalid numbers and over-budget/short frames rejected.
  The socket listener is root-created, so clients check server UID 0.
- Unprivileged gateway holds the RAM-only attachment vault (8 MiB each,
  32 MiB/16 items total, TTL 600s, 120s one-use scoped grants) and existing
  request budgets (6/user/minute, 24 globally). Lazy pruning at least between
  jobs; not a guarantee of byte erasure. No cross-chat or cross-profile grants.
- Root broker accepts only the configured gateway UID, validates six fixed
  backend operation shapes, uses the pinned existing root operator without
  shell or arbitrary command/path admission. No model or consent peer has
  direct access to broker. The gateway is trusted to enforce consent;
  compromising its service UID is outside this trust boundary.
- Root broker checks revision, creates a root-only in-flight marker at
  /run/tethys-c008-backend-fault before starting the operator, and clears it
  only after a normal valid completion. Unexpected death, timeout, malformed
  response or uncertain operator/guard cleanup retains the marker. Deadline
  330s, no automatic retry. A killed operator may leave a transient systemd
  unit/guard; the marker blocks broker reuse, not other manual root actions.
  Do not manually run more jobs or clear it until reviewing C005 state, active
  units, guard and original acceptance. Reboot clears /run; full reboot
  acceptance remains a separate gate.
- No user-controlled outbound URL outside existing C005 fetch validation.
  Yandex is visual-reference only, trace.moe anime-only. No uploads to a
  provider without scoped consent. Private/Tor denied without downgrade.
- The front-end handles one active job at a time; it is not a throughput or
  high-availability guarantee. IPC receive deadline 10s, bounded socket
  backlog; gateway backend wait 350s, client wait 365s. No request/payload
  logging added. Provider-derived results may still contain private text.

## Single model-facing tool

src/tethys_evidence/yuki_adapter.py exports TOOL (OpenAI-style function
schema) and ToolSession. Operations: search, fetch, quick_lookup, pdf,
reverse_image. Profiles remain explicit. Optional market scope is part of
ordinary Standard text search. No provider, raw attachment bytes, user/chat
identity, or consent ID in model arguments. Trusted application supplies a
Principal and AuthorizedVisual derived from an actual user-approved consent
grant; the adapter maps mode to the admitted provider and the matching grant.
The server vault is authoritative for expiry and one-use semantics. No
automatic grant creation. The adapter speaks local IPC via LocalClient;
actual remote Open WebUI/Telegram integration is not installed.

## Acceptance

CI includes real Linux UID-separated IPC across two Unix sockets with a
deterministic mock backend, plus the existing isolated systemd worker test
and static verification of the candidate systemd units. CI is not evidence
of guest provider availability or production socket activation.

After both CI suites pass, run one reviewed revision-pinned guest command
from /opt/tethys-search-evidence:

```sh
sudo python3 -B scripts/c006_c007_gateway_fixture.py --guest
```

The root-only fixture preflights the existing operator, checks C005 before
and after, creates a temporary /run directory and real root-created Unix
listeners, runs a separate nonroot gateway UID and distinct model, consent
and unauthorized client UIDs. It selects unused fixture UIDs outside
systemd DynamicUser range; creates no accounts or persistent units. The
fixture tests peer rejection, role separation, cross-chat ownership,
profile denial, bang denial, attachment removal, PDF path and six categories
plus explicit market, lookup and fetch through the real operator. No real
image upload or repeat of the public/locally photographed bottle; actual
visual provider evidence is from C006. CI alone tests positive one-use
image execution against the mock backend. Outputs only status/counts/timing
for fixed public text probes, not raw query results or attachment content.
Temporary listeners are removed on normal completion. Partial provider
failures are separated from IPC/security gates in probe_checks. A retained
root fault marker or failed C005 verification requires manual inspection;
do not retry blindly.

## Guest local IPC receipt

Operator receipt at 1fc5f47f6d3c0d6c860a0203dde2a01106aa5139:
guest_local_ipc_passed_live_categories_pending. All 17 mandatory checks
passed including C005 before/after, actual UID separation, direct backend
denial, attachment ownership/removal, PDF and explicit profile/provider
denial. Public probes: standard 5 results/8809 ms partial; wiki 1/837 ms
partial; git 5/2353 ms ok; tech 5/2064 ms ok; image 5/1436 ms partial;
video 5/1868 ms partial; market 5/1585 ms ok; fetch 2974 chars/2457 ms ok;
PDF 1 page/1007 ms ok. Wiki quick lookup with fetch_top=0 returned
insufficient (0 excerpts/8979 ms), not an IPC or execution failure.
Eight of nine text probe checks passed. No provider reliability or
production remote acceptance claim.

Pinned upstream Wikipedia returns description in list rows and extract
in infobox content; Wikidata can merge content/links into an infobox.
New C007 ingestion validates engine provenance, exact Wikimedia entity
ID and matching source link, bounds content and separates fetch targets
from nonempty evidence. Merged infobox content is attributed to the
entity reference, not claimed to be an independently fetched excerpt.
No arbitrary attributes are converted into claims. Exact entity-title
match permits a structured description without a repeated entity name;
body query coverage remains zero and match_basis records this distinction.
A relevant fetched document is preferred over an aggregator extract of
the same URL. No extra LLM and no automatic fetch beyond explicit fetch_top.
Guest improvement subsequently verified at the installed revision below.

## Accepted local installation and implementation

scripts/c006_c007_gateway_install.py implements apply, verify, rollback
with an exact revision, C005 preflight, collision refusal, three locked
non-login service accounts and two dedicated groups, root-owned config
and unit hashes. It starts only the two local Unix sockets, exercises
PDF, role/ownership/profile denials and the actual gateway namespace,
then performs fixed public text probes including wiki lookup with 0 and
1 document fetch. Only after mandatory gates pass does it enable sockets.
Provider results are separate from safety acceptance. No image upload.
Failed acceptance rolls back only newly created C008 files/units when
safe; dedicated accounts are retained for operator review. An in-flight
fault marker is never cleared automatically. No reapply/upgrade over an
existing installation, no account collision adoption, no remote access
or service credentials. CI adds a disposable systemd install/rollback
fixture with a fake operator and fake C005 verification; this tests the
actual socket activation and service permissions but not the real
Search VM. Do not deploy until the exact revision has passed this fixture.

## Review-only deployment templates

deploy/c008 contains backend/gateway .socket and .service files and an
intentionally invalid local.json.example. The operator has installed these at the accepted revision; do not copy/enable a second set.
Production config must be root-owned 0644 under root-owned 0755
/etc/tethys-c008, pin exact reviewed revision and three distinct nonroot
service UIDs. Dedicated gateway user/group and dedicated client group
required; model/consent service UIDs must be distinct and authorized only
for their role. Socket filesystem mode 0660; UID checks remain mandatory.
Gateway service has PrivateNetwork, AF_UNIX-only, no privileges,
256 MiB limit, inaccessible sensitive runtime paths. Root broker requires
host namespace/systemd/nftables for existing operator; resource-limited
but not equivalent to the unprivileged gateway sandbox. Stop sockets and
services before upgrading the checkout, do not update a running import
tree. The exact installed revision is accepted below. Do not update the running import tree. Remote ingress remains a separate step.

## Accepted permanent local services

Guest apply receipt at 1fba66fedc54a082f3b7ff4c7cbb0ac10f2758f7:
local_services_ready_remote_ingress_pending. 14/14 mandatory checks true;
both services active/running. TCP listeners unchanged, C005 verified,
no backend fault. PDF one page, Standard three results (2071 ms,
zero unresponsive engines), fetch 2974 chars (2581 ms). Wiki Quick
Lookup without document fetch: one excerpt (2742 ms); with one document
fetch: three excerpts (4462 ms). Each observed two snippet sources and
one structured source, zero unresponsive engines. This is query-specific
functional evidence, not provider reliability. Reboot and sustained load
remain open. Keep this checkout pinned; remote transport is a separate
checkout. See [remote transport](c008-remote-transport.md).

## Remote ingress still pending

Existing C003 AI TLS endpoint and narrow source ACL are the planned transport
boundary; no new public listener. Its present raw /search route and single
AI BasicAuth identity are not sufficient to enforce per-user consent.
Design needs separate authenticated model/consent paths with trusted
identity binding, no model access to consent credentials, bounded bodies
without persistent buffering/logging, and strict upstream role separation.
Verify live nginx configuration and actual AI bridge process identity
before modifying anything. Do not open the root broker to TCP, add sudo to
Yuki, or treat a supplied user/chat string as remote authentication.
