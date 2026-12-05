# C001 — Guest infrastructure accepted

Date: 2026-12-05. Status: C000 and C001 accepted; C002 pending. Evidence: [C001 acceptance](docs/acceptance/C001.md).

## Current baseline

One operator-provisioned Debian 13.8 VM on the selected laptop PVE host; 4 vCPU, 6 GiB allocated RAM, 24 GB disk, standard VirtIO NIC. Installed official Docker Engine 29.10.1, Compose 5.8.1, containerd 2.4.2, Buildx 0.39.1 and QEMU guest agent. Docker/containerd/QGA active, Docker enabled, DNS and overlay reachability verified, Docker pull/run and actual Compose smoke passed, package audit clean, no failed systemd units or pending package upgrades at acceptance. Repository checked out at /opt/tethys-search. No SearXNG or externally exposed application ports yet. No private NIC configured. No modification to inference, memory, proxy, PVE or router infrastructure.

## Next action — C002

Obtain target-scoped authorization for C002. Verify current SearXNG upstream image and configuration against official docs and pinned revision; choose immutable image digest. Create versioned base Compose and sanitized settings with server-side generated secret outside Git. Start only the standard backend, initially loopback-bound; verify HTML and JSON responses, engine availability, timeouts, resource use, bounded logs, restart behavior and rollback. Do not expose public or overlay-wide ports before C003 access policy. No changes to existing proxy, private routing or AI integration during C002. Record exact image digest, runtime tests and limitations before marking gate passed.

## Pending

- Host-level PVE headroom, physical link, backup and power reliability have not been independently audited; operator selected and provisioned host.
- Private transit addressing, VLAN/bridge and upstream ACL details: operator supplies privately at C004.
- Engine groups, browser/filter implementation, reverse-image provider viability, Open WebUI attachment contract, license.
- All acceptance tests after C001 remain unexecuted.

## Resume instructions

Read README.md, AGENTS.md, docs/architecture.md, docs/tool-contracts.md, docs/roadmap.md, docs/research.md and docs/acceptance/C001.md. Continue at C002. Do not repeat C000/C001 unnecessarily; recheck guest health before deploying. Preserve existing inference and memory services. Update this checkpoint in the same commit as each accepted milestone. Record test evidence, failures, rollback and next action.
