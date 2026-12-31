# Tethys Search

Self-hosted metasearch and web retrieval for a small family and Yuki (Tethys AI). It combines native SearXNG with deterministic retrieval tools, without another LLM or mandatory paid API.

## How it works

- **Family:** native SearXNG Simple theme, with a camera in the search bar, image upload or HTTPS URL dialog, optional textual hint and crop, compact privacy/engine selection. Standard text search uses the native form and native results. Private/Tor text and image searches use the authenticated gateway and render inline; they never fall back to Standard. The old reverse-image page redirects home to the camera dialog.
- **Network:** three explicit IPv4 profiles: Standard, Private via the dedicated VPS tunnel, Tor through Private. Existing isolated workers, firewall, TLS, Basic auth and SSRF controls remain. The family and AI clients have separate authentication; only family has a time quota.
- **Yuki:** Open WebUI native Workspace Tool (seven compact operations in the simple adapter); shell toolkit is optional. Text, image/video discovery, quick lookup, webpage fetch with HTTP/Chromium extraction, PDF/OCR, reverse image retrieval. Selected chat attachments are passed by the trusted adapter, normalized, sent only to the chosen provider and cleaned up.
- **Providers:** Standard native web engines include DuckDuckGo, Seznam, Yahoo and Google CSE; Google CSE can be unreliable. Private/Tor use their configured pools (e.g. Bing/DDG/Wikipedia). Reverse image selects one explicit provider per role: Tineye via SearXNG for exact copies, IQDB for artwork, trace.moe for anime frames, Bing Visual and Google Lens for general visual and product. Yandex is removed for text and reverse image. Rows come from the path that actually produced them: an executing page with provider-issued tokens, not a plain read; the Bing knowledge API and a static Lens read produced no rows. No automatic external image loads in restricted result views.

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

## Deployment

- `/opt/tethys-search`: the single root-owned production checkout (SearXNG compose, fetch workers, backend, HTTP bridges and family UI).
- `/opt/tethys-search-dev`: Yuki's development checkout. Existing development changes are preserved. Work here, not in production.

On the existing Search VM, run from a fresh root-owned clone of the desired revision:

```sh
sudo python3 -B scripts/replace_search.py
```

The script consolidates legacy checkouts, updates systemd/nginx paths, renews local runtime binding and restarts the four API sockets. Existing containers, network namespaces, accounts, credentials, Python dependencies and search settings remain. Private/Tor renew current worker identity per request against the stable network-policy hash, so a healthy reboot/restart needs no redeployment. No upstream provider tests are run. Backups and rollback are under `/var/lib/tethys-search/replace-*`. Use `--reset-core` only when intentionally rebuilding the Standard SearXNG container and resetting settings.

The installed C005 venv and filter data, and C004 supervisor in `/usr/local/lib`, are runtime dependencies, not separate Git checkouts. Fetch code runs directly from production; changes to the dependency lock require the matching venv refresh. Old migration scripts are historical. The Open WebUI client needs separate deployment only when its adapter changes.

## What remains

- Improve Google/CSE reliability, reverse-image provider coverage (especially Google Lens), onion discovery and video/market relevance; investigate current failures with real requests as needed.
- Improve UI using family feedback. Restricted results are compact inline references; full native image-grid/pagination parity is not yet implemented. Standard engine choices depend on installed providers; Yandex is no longer a provider in any role.
- Consider a simpler replacement of the legacy C005 orchestration and reduce runtime friction, while preserving profile isolation and actual protection against unsafe local-network fetches.
- Previously requested but not implemented: automatic Google CAPTCHA solving and a fingerprint-spoofing browser. Those requests were declined by the previous assistant; no such integration is present. Provider refusals and unavailable engines are reported, not silently bypassed. Mandatory operator stages and extensive checkpoint documentation were deliberately removed.

This repository's current revision describes code, not a claim that the latest build has been deployed or verified against every live provider. Use the actual VM and appropriate logs to diagnose it.
