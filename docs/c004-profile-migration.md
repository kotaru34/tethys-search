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
