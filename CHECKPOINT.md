# C002 — SearXNG deployment candidate

Date: 2026-12-05. Status: C000 and C001 accepted; C002 candidate in Git, live tests pending. Evidence: [C001 acceptance](docs/acceptance/C001.md).

## Current baseline

One operator-provisioned Debian 13.8 VM on the selected laptop PVE host; 4 vCPU, 6 GiB allocated RAM, 24 GB disk, standard VirtIO NIC. Installed official Docker Engine 29.10.1, Compose 5.8.1, containerd 2.4.2, Buildx 0.39.1 and QEMU guest agent. Docker/containerd/QGA active, Docker enabled, DNS and overlay reachability verified, Docker pull/run and actual Compose smoke passed, package audit clean, no failed systemd units or pending package upgrades at acceptance. Repository checked out at /opt/tethys-search. No SearXNG or externally exposed application ports yet. No private NIC configured. No modification to inference, memory, proxy, PVE or router infrastructure.

## Next action — C002

Obtain fresh target-scoped authorization for C002 and temporary sudo. The operator confirmed removal of the earlier temporary sudo rule; do not assume remote authorization persists. Synchronize the clean checkout to the approved commit using a fast-forward only. Review [deployment runbook](deploy/searxng/README.md), verify the pinned image and upstream settings, run the bootstrap and smoke tests, inspect service status, engine health, resource consumption, port exposure, restart and rollback. No proxy, private routing or AI integration changes. Record actual test evidence before accepting C002; the deployment candidate has not been run on the VM.

## C002 candidate regression checks

Smoke hardening commits `40f1a15` and `4ba7b26`: reject HTTP redirects, validate JSON object and engine provenance types, bound individual readiness connection timeouts and report readiness failures without a traceback. Local offline regression suite passed 5/5 (`python3 -m unittest discover -s tests -p 'test_smoke_searxng.py' -v`); both tested files matched the committed blob hashes. This is not live SearXNG acceptance. Resume with fresh scoped authorization and the live runbook above.

## Pending

- Host-level PVE headroom, physical link, backup and power reliability have not been independently audited; operator selected and provisioned host.
- Private transit addressing, VLAN/bridge and upstream ACL details: operator supplies privately at C004.
- Engine groups, browser/filter implementation, reverse-image provider viability, Open WebUI attachment contract, license.
- All acceptance tests after C001 remain unexecuted.

## Resume instructions

Read README.md, AGENTS.md, docs/architecture.md, docs/tool-contracts.md, docs/roadmap.md, docs/research.md and docs/acceptance/C001.md. Continue at C002. Do not repeat C000/C001 unnecessarily; recheck guest health before deploying. Preserve existing inference and memory services. Update this checkpoint in the same commit as each accepted milestone. Record test evidence, failures, rollback and next action.
