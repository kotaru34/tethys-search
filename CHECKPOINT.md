# C001 — Infrastructure preparation

Date: 2026-12-05. Status: C000 complete; operator selected the laptop PVE host. C001 in progress; no deployment or runtime tests performed.

## Decisions accepted

Single VM, Debian 13 + Docker Compose, 4 vCPU, **6 GiB RAM, 24 GB disk**, Multi-NIC (two VirtIO NICs), standard/private VPS/Tor profiles; reuse existing Caddy and optional PostgreSQL. Family standard UI plus Yuki's three tools with semantic categories, profile-bound result references, real reverse image search (image URL and authorized chat attachment), default Chromium adblock, full Tor/onion features including experimental ones. No additional LLM or mandatory paid API.

## Pending

- Selected laptop PVE host: validate current headroom, storage, link, uptime/power and private transit capability. Comparative benchmarking of alternative hosts is no longer required.
- Addressing, VLAN/bridge, upstream routing and ACL details: operator supplies privately.
- Exact dependency versions, engine sets, browser/filter implementation, provider automation viability, Open WebUI attachment contract, license.
- All acceptance tests in roadmap remain unexecuted except documentation baseline.

## Next action — C001

Run `bash scripts/pve-preflight.sh` as root on the selected laptop PVE node only, if needed to verify capacity and network readiness. Output is local/private; redact node names, IPs, MACs, VM names and storage identifiers before publishing. Do not commit raw output. Check 6 GiB RAM headroom plus host reserve, 24 GB storage plus update/snapshot margin, NIC paths and existing service contention. Provision baseline Debian 13 VM with 4 vCPU, 6144 MiB RAM, 24 GB disk and standard VirtIO NIC; add/configure the private NIC at the private routing gate. Install Docker Engine/Compose and QGA, run smoke checks, record sanitized results.

## Resume instructions

Read README.md, AGENTS.md, docs/architecture.md, docs/tool-contracts.md, docs/roadmap.md and docs/research.md. Start at C001; do not repeat C000 or claim tests passed. Preserve existing inference and memory services. Update this checkpoint in the same commit as each accepted milestone. Record test evidence, failures, rollback and next action.
