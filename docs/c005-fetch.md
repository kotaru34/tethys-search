# C005 — bounded HTTP retrieval and offline Chromium

## What is delivered

One VM, no new DB, no model call, no new public HTTP/MCP endpoint. The standard SearXNG, existing Caddy, C004 runtime, router and inference host are not reconfigured. C005 is initially a root-only operator CLI, not an Open WebUI integration. The future authenticated gateway will have to bind caller authorization and result IDs to profiles (C008).

```mermaid
flowchart LR
  R[Operator / future gateway] --> J[One offline extraction job]
  J -->|Unix socket, selected group| B[Bound HTTP broker]
  J --> H[Trafilatura / DOM Markdown]
  J --> C[Sandboxed Chromium, no external interface]
  C -->|route.fulfill only| J
  B --> P{Explicit profile}
  P --> S[Standard UID-scoped nft guard]
  P --> V[Existing private namespace]
  P --> T[Existing Tor SOCKS-only namespace]
```

Each job has a fresh transient systemd broker and offline extraction process. Three dedicated locked non-login broker accounts isolate the profile sockets by ownership/group; the renderer is a distinct dynamic UID with only the selected supplementary group and a fresh network namespace containing loopback. No TCP listener, no Docker socket, no global proxy, no standing agent sudo, no new NIC. Chromium never receives an Internet route. Its browser context blocks service workers, downloads, WebSockets, non-GET/HEAD, secondary document navigation and media; every accepted resource is fulfilled by the same profile broker. The broker performs destination policy on every connection and redirects. A failed or missed interception cannot silently fall back to direct network access. Chromium uses `chromium_sandbox=True` and verifies real PID/network namespace and Seccomp-BPF status before navigating the user page. Never add --no-sandbox, relax system policy or run as root to make it work.

The standard broker uses a dedicated UID and scoped nftables output chain allowing public IPv4 TCP 80/443 via the existing default interface plus TCP/UDP 53 to one selected public resolver. Local/connected private, special-use, multicast, link-local, metadata and additional operator-protected ranges are rejected. Private/Tor brokers join only the already accepted C004 worker namespace; they do not get host routes. Tor performs remote SOCKS RESOLVE, validates the returned IPv4, then connects to that numeric address through SOCKS with a per-job auth isolation value and retains the original HTTPS Host/SNI. No local DNS for Tor. A valid v3 onion name is passed directly to Tor and is never resolved through standard/private DNS. HTTPS verification is mandatory. The live Tor pinning and onion fetch still require actual guest/provider evidence. C004's external router failure test remains pending; private/Tor arbitrary payloads are **not admitted** by this operator CLI.

## Retrieval

- GET/HEAD only. HTTP(S) default ports 80/443, explicit public IPv4 validation, reject IPv6, credentials, malformed/numeric ambiguous hosts, internal suffixes, nonpublic addresses and mixed DNS A answers.
- Explicit A lookup with the selected DNS resolver; TCP connects to the validated numeric IP, no second resolver lookup. Redirects revalidate every hop, reject HTTPS downgrade and onion/clearnet transition. Browser subresource redirects deliberately fail closed instead of aliasing origins or letting Chromium follow them.
- HTTP first, text/HTML/JSON/XML extraction; Trafilatura extraction only (its downloader is not used), deterministic DOM-to-Markdown for documentation, headings, links, lists, fenced code and tables. Five modes: auto, article, documentation, full (body minus boilerplate), rendered. Auto only launches Chromium for a small-content heuristic; access denial/rate limit does not trigger a bypass attempt. Browser render is bounded and not a universal SPA/browser replacement.
- Default ad/tracker filter: built-in known tracker domains and path tokens, plus the generic pure-domain rules from immutable EasyList and EasyPrivacy upstream sources. Two pinned files are downloaded at install, checked against their Git blob hashes and recorded with SHA-256; no request-time filter update. Source upstream: https://github.com/easylist/easylist/tree/7b802008705e6f736f60815805828d766408ec6f. Upstream license applies to the downloaded lists; they are not redistributed in this repository. This is deliberately a domain-only subset, not complete ABP syntax, cosmetic CSS, scriptlets or a full uBlock Origin equivalent. Per-job exact-host exceptions never bypass SSRF or media policy.
- 2 MiB maximum wire and decoded response per hop, gzip/deflate bounded, 12 MiB aggregate budget, 48 HTTP requests, at most five redirects, no response cookies or auth reuse. Default 16,000 output characters, max 48,000. Structured metadata, method, status, elapsed time and truncation flag. Web text is untrusted data. Unsupported media/PDF/image upload is not silently treated as HTML. Binary transport is a bounded building block for C006; attachment admission and reverse-image providers are not implemented here.

## Resource envelope

One global job lock; broker 128 MiB / 24 tasks, offline extraction+browser 768 MiB / 192 tasks, 150% CPU quota for extraction job. No swap for these units, no persistent browser profile or private payload cache. Broker budget 75 seconds, systemd hard bounds 110 seconds broker / 95 seconds offline job. Fresh browser context, temporary directories and root-owned installation. Preflight requires 3 GiB disk free and 1.2 GiB available memory, per-job 1 GiB available. RAM values are ceilings, not measured RSS. C004 standard and two candidate workers remain unchanged. No general-purpose browser automation, login, CAPTCHA handling, POST/upload, or arbitrary port support.

## Operator apply

At a revision-pinned root-owned checkout, run:

```sh
sudo python3 scripts/c005.py apply
```

Preflight requires the successful live C004 receipt at the previously applied revision and active supervisor/namespace identity; docs-only changes to checkout do not alter installed C004. The installer uses only missing Debian packages (Chromium, sandbox, Python venv, certificates/fonts, tcpdump), existing package versions recorded; CPython 3.13 amd64 dependencies have a SHA-256 wheel lock. The installer copies root-owned code and public filter snapshot into its own library path, keeps private config under the existing protected configuration parent, and runs both baseline and fetch regression suites. A single fixed-public-input smoke batch checks distinct standard/private exits, actual Tor exit, HTML in every profile, structured documentation, default adblock and sandboxed Chromium in every available profile. It collects independent provider/runtime failures without changing profiles. No private user payloads or exit IPs in the receipt. No new external service is exposed.

Receipt: `/var/lib/tethys-search/acceptance/C005.json`. Successful status is `local_fetch_ready_external_gates_pending`, **not** full privacy or integration acceptance.

```sh
sudo python3 scripts/c005.py verify
sudo python3 scripts/c005.py retry
sudo python3 scripts/c005.py rollback
```

Retry only a completed installation with a failed smoke receipt at the exact same installed revision, after inspecting the reason; no automatic retry. Rollback stops only managed transient C005 units, checks no account processes remain, retains installed dependencies/code/locked accounts for diagnosis and disables admission via the receipt. An unexpected stale firewall table is retained for review, never flushed. No unrelated package removal, no global network configuration, no automatic C004 restart. Failed installation before manifest requires explicit recovery review.

After successful local C005 gates, root may exercise **standard** only with JSON via stdin (avoid URLs in command arguments):

```sh
sudo python3 scripts/c005.py fetch <<'JSON'
{"url":"https://docs.python.org/3/library/ipaddress.html","profile":"standard","mode":"documentation","max_chars":16000}
JSON
```

Private and Tor fixed smoke tests are allowed but arbitrary requests stay blocked until external router and gateway binding acceptance. Do not expose root CLI or grant agent sudo. No user payload in service stdout/journal; root CLI returns JSON to the operator's terminal. Receipt stores bounded status, counts, timings, filter revision and package versions only.

## Testing and limits

CI exercises actual HTTP socket reads, redirect/SSRF rules, DNS pinning and mocked Tor protocol choices, compressed data limits, HTML extraction, deterministic adblock, real nftables UID isolation inside synthetic namespaces, and real sandboxed Chromium in systemd PrivateNetwork with a synthetic Unix broker and JavaScript. CI downloads pinned upstream filter inputs and a Playwright-matched browser; the target guest uses its Debian Chromium. Exact production package compatibility, Tor SOCKS behavior, current web provider behavior and actual VM resource usage remain live gates. The disposable Ubuntu CI runner may require an AppArmor userns setting solely in that runner; the operator script never changes host sysctls or disables Chromium sandbox. C004 external router tunnel loss, live packet capture, restart/reboot, gateway binding and full onion coverage remain pending. Browser request budgets and blocked redirects/media can reduce page completeness; no claim of universal retrieval or complete adblocking.

Next: C006 authorized attachment/image retrieval and reverse image adapters; C007 deterministic evidence selection/Quick Lookup; C008 authenticated model-facing integration; C009 full acceptance.
