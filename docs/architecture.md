# Architecture baseline — C000

## Deployment and boundaries

One Debian 13 VM, 4 vCPU, 6 GiB RAM, 24 GB disk, two VirtIO NICs on Proxmox. The operator selected and provisioned the laptop PVE guest; guest baseline is accepted (see [C001 evidence](acceptance/C001.md)). Host-level readiness was not independently audited. Existing Caddy terminates TLS; use independent authorization for family UI and AI endpoints. External PostgreSQL is optional, not a dependency. No new Caddy or PostgreSQL. Prefer thin provisioning where supported; monitor disk growth. One Compose deployment and shared image layers, separate worker instances only where isolation requires them. Base SearXNG first; no additional LLM, embedding model or GPU.

```mermaid
flowchart TD
  H[Family browsers] --> C[Existing Caddy]
  A[AI / Open WebUI] --> I[Direct authenticated IPv4 AI ingress]
  C --> S[Standard SearXNG UI]
  I --> G[Future search gateway / MCP]
  G --> N[Standard worker namespace]
  G --> P[Private worker namespace]
  G --> T[Tor worker namespace]
  S --> N
  N --> I1[NIC 1: ordinary route]
  P --> I2[NIC 2: private transit]
  T --> X[Tor SOCKS only]
  X --> I2
  I1 --> W[Normal WAN]
  I2 --> R[Router private policy / VRF]
  R --> V[VPS tunnel exit]
```

Diagram is logical, not an actual deployed network. Each profile uses its own SearXNG runtime if needed, fetch/lookup clients, DNS and connection pools. Shared gateway may dispatch only to explicit allowlisted internal endpoints; must not serve as an alternate forwarder. Prefer isolated state and temporary browser contexts; private/Tor query caches off by default. Local Linux namespaces and external router enforce fail-closed independently. No CAP_NET_ADMIN in application workers. Host-side firewall must not be bypassed by Docker. IPv6 is explicitly unsupported and rejected; no dual-stack or IPv6 fallback. DNS, redirect, subresource, favicon, image proxy and reverse-image upload paths must obey the same profile. Tor workers reach only SOCKS, with remote resolution; Tor transport itself rides private NIC. Shared kernel is a conscious limitation, not VM-grade isolation.

## Search

SearXNG standard Simple UI, black theme and image proxy, user-local preferences, domain ranking/blocks, engine weighting, language and search operators where supported. Family users share standard backend. Separate authenticated AI ingress and per-client rate budgets; family service remains responsive under AI load. Caddy access logs must omit sensitive request data (including image URLs), private endpoints not public. Browser clicks on external results do not inherit server egress. Semantic groups mapped to engine allowlists; exact engine membership validated per upstream version and egress. Engine-specific syntax is exposed only for human UI; untrusted AI query syntax cannot override routing or provider policy.

## Fetch and filtering

HTTP fast path, Trafilatura extraction (including docs/code/tables/links as feasible), optional sandboxed non-root Chromium/Playwright on demand. Default ad/tracker blocking using local filter snapshots (EasyList/EasyPrivacy candidates) with request interception and optional cosmetic cleanup; no mandatory new DNS service. DNS blocking optional, independently scoped by profile; never route private DNS to ordinary resolver. Disable or strictly control service workers; independently enforce SSRF policy on every redirect, connection and browser subresource, including explicit IPv6 rejection, DNS rebinding, private/public IP checks and overlay ranges. Block access to internal services and metadata endpoints at network layer. Only HTTP(S), valid onion names via Tor, bounded time/body/decompression, process limits and temporary files. Adblock exceptions are task-local, explicit and cannot bypass security. Avoid media downloads by default where not needed; preserve content when filters would break docs or image matching. No root, no --no-sandbox, no Docker socket.

Global initial browser concurrency ceiling two, start with one and admit another only after resource/latency tests. Use cgroup memory limits, PSI and bounded queues; measure RSS/PSS and disk use including old image layers. Resource caps, timeouts, failure behavior and swap policy to be verified; do not persist private payloads to swap without a considered policy.

## Reverse image search

Required first-class operation under search_web. Accept authorized attachment reference or image URL, optionally an internal result ID; resolve through trusted, bounded attachment bridge (never arbitrary internal URLs or unrestricted API token). No text-only approximation. Strip metadata by default; bound file bytes/pixels and validate decoders; retain original pixels where practical. Do not publish temporary uploads or persist private image payloads. External providers may receive image bytes/URL: enforce user authorization, explicit provider policy, no silent upload or cross-profile retry. General image matches and specialized art/anime sources are separate ranked result kinds. No face identification feature. TinEye URL-only SearXNG adapter is baseline candidate; other adapters subject to provider terms and live tests. Report unsupported and rate-limited providers honestly. Do not bypass CAPTCHAs or access restrictions.

## Quick lookup

Deterministic structured facts and extractive sentence selection from infoboxes, snippets, Wikipedia/Wikidata and narrowly fetched sources. Normalize entities, deduplicate URLs and text, rank by lexical/entity coverage and provenance, select diverse evidence (e.g. BM25/MMR). 1–3 sentences, cited URLs, retrieval date, explicit ambiguity/insufficient/conflicting status. No generative rewriting by another model; confidence is heuristic, not calibrated truth. SQLite TTL cache for standard only initially. No PostgreSQL unless justified.

## AI integration

Three tools with explicit profiles and typed requests, opaque profile-bound result IDs, structured errors, bounded response sizes and source metadata. Standard native Open WebUI search/loader compatibility may be exposed separately for testing, not as duplicate model-facing tools. Verify exact installed version, attachment handling and MCP transport. Private sessions must disable memory writes by enforceable policy; Open WebUI history and citations must be separately considered. Treat fetched text as untrusted data.

## C004 implementation

See [IPv4-only profile runbook](c004-ipv4-profiles.md) for the actual candidate: separate Docker network-none workers, dedicated uplink namespace, Tor SOCKS-only worker, root-only local admission until C008, and the external router fail-closed trust boundary. Existing standard C003 ingress remains unchanged.

## C005 implementation

See [fetch runbook](c005-fetch.md). Each fetch starts a bounded profile-specific unprivileged HTTP broker and offline extraction job; the latter has no Internet interface and uses a group-restricted Unix socket. Chromium runs sandboxed with intercepted resources fulfilled by the broker. DNS A records and each redirect are checked before pinned IPv4 connection; Tor uses SOCKS remote resolution. Standard egress is constrained by a temporary UID-specific nftables table. Default domain-only ad/tracker rules are content-pinned. One job globally, 128 MiB broker and 768 MiB offline worker ceilings; no new public listener or LLM. Fixed public profile smoke only for private/Tor until external and gateway acceptance. C005 CI passed; target application not yet verified.
