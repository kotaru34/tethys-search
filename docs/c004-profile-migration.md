# Profile gateway migration

From the existing root-owned Search candidate checkout (/opt/tethys-search-q),
fetch c009-c010-acceptance and detach at the reviewed exact commit.
Run `sudo python3 -B scripts/c004_profile_migrate.py apply --revision <SHA>`.
Use a quiet window. The transaction verifies the accepted quality receipt and
rollback bundle, rechecks C004 worker settings and exit metadata, seals the
local runtime, switches the existing two checkouts and their manifests, and
tests one Private local search, one Tor HTTPS search and one Standard search.
The same script supports inspect, verify and rollback at the exact pin.
The seal and backup data remain local; receipts contain only aggregate evidence.
Expected status: profile_gateway_ready_native_update_pending.
A failed candidate is rolled back if the runtime and saved byte sets permit;
a retained backend fault requires review. The previous native 0.5.0 tool
continues to work for Standard. The operator must install the generated 0.6.0
native import only after successful Search acceptance.

Core: run the existing product check with --profiles for actual Private/Tor
search from the Open WebUI container, then without --profiles for Standard and
local attachment regressions; build the import with scripts/build_owui_tool.py, import/update
the existing tethys_search tool via Workspace, then run scripts/c009_core_registry.py
at the same exact pin and test explicit Private/Tor searches in a new chat.
Real router outage evidence is deferred per operator constraint; design-level
approval rests on the read-only router audit and synthetic XFRM CI.

## Live Search acceptance

2026-12-12: operator receipt at 1239113d1042d6a98189c2af3e079bf1203aa882 returned profile_gateway_ready_native_update_pending. All 17 checks true; private local 2 results/10840 ms, Tor authenticated TLS 2 results/6143 ms, Standard search passed, all three exit metadata states as expected, operator OCR complete, seal current. Exact offline and six-layer CI independently verified successful (48914749270, 48914749305). Current Search production is 1239113d. Next: Core profile smoke and native 0.6.0 import/registry/chat acceptance. Actual router fault deferred as documented.

## Live Core acceptance

2026-12-12: Core generated native 0.6.0 smoke at production 1239113d1042d6a98189c2af3e079bf1203aa882 returned owui_client_ready; all six checks true. Private partial 1 result/4177 ms; Tor ok 2 results/5888 ms. Media unsupported and PDF blocked in both profiles. Open WebUI version verified. Candidate source SHA-256 4851bb4ec936a73a62e5a6f573394a5be4468e6dd884bf911e3d87f9446b536f. Operator receipt; actual Workspace registry update and chat verification pending.

Real native Tor chat observed; relevance issues documented in [quality review](c004-profile-quality.md).
