# Research notes — 2026-12-05

Checked documentation; no live provider/deployment tests performed.

- SearXNG search API: https://docs.searxng.org/dev/search_api.html — GET/POST form queries, explicit category and enabled JSON output.
- TinEye engine: https://docs.searxng.org/dev/engines/online_url_search/tineye.html and https://docs.searxng.org/_modules/searx/engines/tineye.html — built-in reverse image adapter supports URL input only; does not use official API. Verify provider access and allowed usage before enabling.
- Candidate general reverse-image integrations: https://github.com/dessant/search-by-image — browser extension as an upstream reference, not a server API or evidence of automated response extraction. Google Lens, Yandex Images, Bing Visual Search and TinEye may have restricted/unstable web interfaces or paid APIs; no promised availability. https://services.tineye.com/
- Specialized candidates: https://trace.moe/about and https://github.com/soruly/trace.moe-api — anime scene search and API; SauceNAO and IQDB for artwork, validate limits/terms. No local Internet-scale image index.
- Open WebUI: https://docs.openwebui.com/features/extensibility/mcp/ — current docs describe file ID access to authorized attachment content; validate on installed version, prefer scoped bridge and not broad credentials. Attachment ingestion remains an integration risk.
- Playwright: https://playwright.dev/docs/network and https://playwright.dev/docs/api/class-browsercontext — route request interception; service workers may bypass route interception, block them where appropriate. Route interception alone is not a security boundary.
- Adblock candidates: https://github.com/ghostery/adblocker (Playwright integration in JS), https://github.com/easylist/easylist (filter subscriptions). Prefer local pinned filter lists and integrated browser interception over new DNS service; evaluate Python-compatible matching or lightweight JS integration before choosing implementation. Confirm filter licenses, update process and false positives.
- SearXNG engines list: https://docs.searxng.org/user/configured_engines.html — category pools must be verified with actual configured version, credentials and egress.
- Other references for subsequent verification: https://docs.searxng.org/admin/settings/ , https://trafilatura.readthedocs.io/ , https://docs.docker.com/engine/install/debian/ , https://pve.proxmox.com/pve-docs/ , https://caddyserver.com/docs/caddyfile/directives/basic_auth , https://spec.torproject.org/socks-extensions.html .

Do not confuse candidate support with working integrations. Pin upstream revisions during implementation and update this file with verification dates and sanitized test evidence.
