# C000 — Architecture baseline

Date: 2026-12-05. Status: documentation initialized; no deployment or runtime tests performed.

## Decisions accepted

Single VM, Debian 13 + Docker Compose, 4 vCPU, **6 GiB RAM, 24 GB disk**, Multi-NIC (two VirtIO NICs), standard/private VPS/Tor profiles; reuse existing Caddy and optional PostgreSQL. Family standard UI plus Yuki's three tools with semantic categories, profile-bound result references, real reverse image search (image URL and authorized chat attachment), default Chromium adblock, full Tor/onion features including experimental ones. No additional LLM or mandatory paid API.

## Pending

- Host placement: laptop vs Z420; current headroom, storage, link, uptime/power and private transit capability not measured. Laptop hosting memory is not itself a deciding factor.
- Addressing, VLAN/bridge, upstream routing and ACL details: operator supplies privately.
- Exact dependency versions, engine sets, browser/filter implementation, provider automation viability, Open WebUI attachment contract, license.
- All acceptance tests in roadmap remain unexecuted except documentation baseline.

## Next action — C001

Run `bash scripts/pve-preflight.sh` as root on both candidate PVE nodes; compare sustained load, RAM committed/available, storage available, network topology and operational reliability. Output is local/private; redact node names, IPs, MACs, VM names and storage identifiers before publishing. Do not commit raw output. Select host after checking 6 GiB RAM headroom plus host reserve, 24 GB storage plus update/snapshot margin, both NIC paths, uptime and existing service contention. Provision baseline VM only after placement; run Debian/Docker/QGA smoke and record sanitized results. Keep second NIC unconfigured until private routing gate.

## Resume instructions

Read README.md, AGENTS.md, docs/architecture.md, docs/tool-contracts.md, docs/roadmap.md and docs/research.md. Start at C001; do not repeat C000 or claim tests passed. Preserve existing inference and memory services. Update this checkpoint in the same commit as each accepted milestone. Record test evidence, failures, rollback and next action.
