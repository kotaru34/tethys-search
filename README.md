# Tethys Search

Self-hosted metasearch and web retrieval for a small family and Yuki (Tethys AI). It combines native SearXNG with deterministic retrieval tools, without another LLM or mandatory paid API.

## How it works

- **Family:** native SearXNG Simple theme, with a camera in the search bar, image upload or HTTPS URL dialog, optional textual hint and crop, compact privacy/engine selection. Standard text search uses the native form and native results. Private/Tor text and image searches use the authenticated gateway and render inline; they never fall back to Standard. The old reverse-image page redirects home to the camera dialog.
- **Network:** three explicit IPv4 profiles: Standard, Private via the dedicated VPS tunnel, Tor through Private. Existing isolated workers, firewall, TLS, Basic auth and SSRF controls remain. The family and AI clients have separate authentication; only family has a time quota.
- **Yuki:** Open WebUI native Workspace Tool (seven compact operations in the simple adapter); shell toolkit is optional. Text, image/video discovery, quick lookup, webpage fetch with HTTP/Chromium extraction, PDF/OCR, reverse image retrieval. Selected chat attachments are passed by the trusted adapter, normalized, sent only to the chosen provider and cleaned up.
- **Providers:** Standard native web engines include DuckDuckGo, Seznam, Yahoo and Google CSE; Google CSE can be unreliable. Private/Tor use their configured pools (e.g. Bing/DDG/Wikipedia). Reverse image uses Yandex CBIR, IQDB or trace.moe. Google Lens, Bing Visual and Yandex text are not enabled in the current production contract. No automatic external image loads in restricted result views.

The VM is Debian 13 on Proxmox, approximately 4 vCPU, 6 GiB RAM and 24 GB disk. SearXNG runs in containers, existing nginx/Caddy provide ingress, and Python socket-activated services handle AI/retrieval. No new daemon is required for the integrated family UI.

## Where to work

| Path | Purpose |
| --- | --- |
| `deploy/family-visual/` | Native UI assets; integrated.js and integrated.css |
| `src/tethys_remote/` | HTTP bridge, client and ingress |
| `src/tethys_evidence/` | Gateway, extraction, attachments, reverse image |
| `src/tethys_quality/` | Search categories, ranking and profile routing |
| `src/tethys_search/` | HTTP/Chromium fetch infrastructure |
| `deploy/open-webui/` | Native and compact Workspace Tool adapters |
| `scripts/replace_search.py` | Clean replacement for an existing Search VM |
| `tests/` | Optional focused regression tests; legacy stage tests are historical |

## Replace the installed gateway and family UI

Run on the Search VM from a fresh full clone of the chosen revision as root:
```sh
sudo python3 -B scripts/replace_search.py
```
The script force-recreates the Standard SearXNG core from its pinned upstream image and Git-generated settings (discarding local template/CSS patches), replaces the evidence/transport checkouts and the existing candidate checkout (/opt/tethys-search-q, if present), not an incremental migration. Use the clean candidate checkout for future autonomous development; the foundational C005 checkout is a runtime dependency, not the development workspace. It keeps C005, the existing SearXNG cache volume, credentials, worker routing, units and secrets; backs up the old core configuration and existing trees/changed configuration under /var/lib/tethys-search/replace-*; checks the local worker state and nginx syntax; restarts the existing sockets. No upstream provider probes. A rollback restores the old configuration and recreates the pinned core, not the old container writable layer. It renews the local profile binding from the actual isolated runtime. A stale broker marker is archived during replacement only if the existing workers and network guard are idle. Between deployments, the broker also automatically recovers from a retained marker on the next request when local worker/namespace state proves idle; otherwise it returns the retained fault reason. Do not remove live network guards to force recovery. The retained backup and Git history are the recovery points.

This is for an already provisioned VM with the existing C005/C008 layout, not a bare-VM installer. The foundational checkout remains pinned for compatibility. Old stage-specific migration scripts are retained as historical code, not required steps. The Open WebUI client has to be updated separately when its generated tool source changes.

## What remains

- Improve Google/CSE reliability, reverse-image provider coverage (especially Google Lens), onion discovery and video/market relevance; investigate current failures with real requests as needed.
- Improve UI using family feedback. Restricted results are compact inline references; full native image-grid/pagination parity is not yet implemented. Standard engine choices depend on installed providers; Yandex is a visual provider, not an installed text engine.
- Consider a simpler replacement of the legacy C005 orchestration and reduce runtime friction, while preserving profile isolation and actual protection against unsafe local-network fetches.
- Previously requested but not implemented: automatic Google CAPTCHA solving and a fingerprint-spoofing browser. Those requests were declined by the previous assistant; no such integration is present. Provider refusals and unavailable engines are reported, not silently bypassed. Mandatory operator stages and extensive checkpoint documentation were deliberately removed.

This repository's current revision describes code, not a claim that the latest build has been deployed or verified against every live provider. Use the actual VM and appropriate logs to diagnose it.
