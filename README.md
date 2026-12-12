# Tethys Search

**Current focus:** [Profile fetch](docs/c005-profile-fetch.md) and [profile parity](docs/c004-profile-parity.md). Live Search db0ed9f accepted for Private/Tor fetch and Ahmia; native 0.7.0 Core smoke passed with Tor image review; registered 0.7.0 has equivalent Python AST after editor formatting; C004 expanded workers accepted at 9a1c4305; document lookup 0.7.1 accepted live at 8f3f788; native update pending; C006 profile reverse-image runtime accepted at 5320c38d with provider review; native 0.8.0 ready. See CHECKPOINT.md for exact evidence.

**Isolated C006/C007 quality candidate:** [quality batch](docs/c006-c007-quality-batch.md), [live C008 evidence](docs/acceptance/C008Product.md). Based directly on the deployed product pin 95de012; no later thumbnail changes. Native URL chat works after the 0.1.0→0.5.0 correction. Quality code deployed at ef8e35e per the operator receipt; see CHECKPOINT.md.

**C003–C008 completion candidate:** [CSE diagnosis](docs/c003-cse-diagnostics.md), [public image URL](docs/c006-url-visual.md), [family visual page](docs/c006-family-visual.md), [coordinated migration](docs/c006-product-migration.md), [external C004 observation](docs/c004-external-observation.md), [bounded thumbnail candidate](docs/c003-thumbnail-candidate.md), [exact release gate](docs/product-release-gate.md). Based on accepted Q20; not deployed.

Self-hosted metasearch and web retrieval infrastructure for Tethys AI (Yuki) and a small trusted family group. One deployment, independent network profiles, compact algorithmic retrieval, and no additional LLM calls.

**Status:** Q10 Standard production promoted and accepted at b1d4aed; browser text/image/video manually tested by operator. CSE, DDG, Seznam, Yahoo, image and video pools active; local/TLS C008, Web Fetch, Quick Lookup and PDF accepted. [C008OW native Open WebUI Tool](docs/c008-open-webui-native.md) is the primary Yuki integration; all three exact-pin CI workflows passed, actual Open WebUI container smoke and UI registration are pending. The historical C008Y shell setup is superseded. [Q11 candidate](docs/q11-research-candidate.md) passed its three exact-pin CI workflows but is not deployed. Private/Tor external acceptance, Lens and browser visual upload/privacy remain pending. See [CHECKPOINT.md](CHECKPOINT.md).

## Goals

- SearXNG personal/family search: quality engines, explicit selection, domain ranking, deduplication, images/video/news, dark/black UI, browser integration, image proxy.
- One model-facing tool: `search_web` with search, fetch, quick_lookup, pdf and reverse_image operations. Semantic categories, explicit profiles, bounded attachment ownership and consent; no provider credentials in model arguments.
- HTTP-first fetch, algorithmic Markdown extraction, sandboxed Chromium fallback, default ad/tracker blocking.
- Quick lookup: 1–3 sourced sentences, structured sources and extractive ranking, uncertainty, bounded TTL cache; no additional LLM or mandatory paid API.
- Standard, private VPS, and Tor profiles, including onion search/fetch and experimental JS support; no cross-profile fallback.
- Reproducible, bounded-resource, maintainable deployment with tests, backup/restore and documented handoff.

## Deployment baseline

One Debian 13 amd64 QEMU/KVM VM on Proxmox VE; 4 vCPU (host), **6 GiB RAM, 24 GB disk**, two VirtIO NICs, Docker Compose, QEMU guest agent. Host placement: operator-selected Proxmox laptop. Guest resource allocation and standard connectivity verified; host-level capacity, backup and power checks remain operator-owned. Existing Caddy reverse proxy and optional external PostgreSQL are reused; no new Caddy or PostgreSQL instance.

Family users share the standard UI with access control; AI API is independently authorized. All outbound work is bound to the selected profile. Tor rides the private transport. IPv6 is unsupported and rejected by design. See [C004 runbook](docs/c004-ipv4-profiles.md). Identical images and source are shared, isolated runtime state is not.

## Repository layout (planned)

```text
README.md
CHECKPOINT.md
AGENTS.md
docs/
  architecture.md
  roadmap.md
  tool-contracts.md
  research.md
deploy/                 # Compose, pinned images, example config
  searxng/
  network/              # namespaces, firewall, DNS, Tor
  caddy/                # snippets for existing proxy only
src/tethys_search/
  gateway/              # MCP + HTTP, policy and routing
  search/               # engine groups and result normalization
  reverse_image/        # real image-input retrieval
  fetch/                # SSRF-safe HTTP and rendering
  lookup/               # deterministic extractive lookup
  policy/               # profile binding, limits, authorization
tests/                  # unit, integration, privacy and resource tests
scripts/                # preflight, deploy, backup, smoke tests
```

Directories for runtime code are intentionally not scaffolded until the corresponding stage. Documentation describes intended interfaces, not existing services.

## Operator workflow

Prepare and review changes in Git, then run one revision-pinned operator command for each live checkpoint. The command applies the stage, runs acceptance gates and writes a root-owned sanitized receipt. The agent independently verifies via scoped read-only Sentinel; no standing agent sudo or Docker group membership. See [C002 runbook](deploy/searxng/README.md).

## Engineering rules

No upstream core fork unless unavoidable. No credentials, private host addresses, private queries, raw attachments, logs, or operational topology in this public repository. Live configuration belongs outside Git; use sanitized examples. Verify upstream configuration against pinned versions. Never claim a privacy guarantee or deployment success without acceptance evidence. See [roadmap](docs/roadmap.md) and [tool contracts](docs/tool-contracts.md).

License selection is pending; upstream components retain their own licenses.
