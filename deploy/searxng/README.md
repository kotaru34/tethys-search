# C002 — Standard SearXNG (accepted baseline)

Source: upstream [container installation](https://docs.searxng.org/admin/installation-docker.html), [server settings](https://docs.searxng.org/admin/settings/settings_server.html), [search settings](https://docs.searxng.org/admin/settings/settings_search.html), [UI settings](https://docs.searxng.org/admin/settings/settings_ui.html), [search API](https://docs.searxng.org/dev/search_api.html), and [official GHCR package](https://github.com/searxng/searxng/pkgs/container/searxng). Checked 2026-12-05 against docs 2026.12.4+e734a72f5. The official registry lists the amd64 manifest digest used in Compose. Direct pinned raw source retrieval was unavailable during preparation; verify the image's bundled defaults/config loading during live acceptance. Live compatibility is recorded in [C002 acceptance](../../docs/acceptance/C002.md).

The first instance is intentionally loopback-only, one core service, 1.5 GiB memory ceiling, bounded local logs, cache volume, no public proxy, limiter or Valkey. This is a private local smoke environment, not the family deployment. Add Valkey, authorization/rate limits, image proxy and external endpoint only at C003. Do not bind to 0.0.0.0. Native private routing and Tor remain C004.

## Current active release (C002U)

Production is on 2026.12.6-8db8dcca1. Canonical compose.yml now matches the successful promotion; settings.wikidata.yml.example is the current configuration template. See [C002U acceptance](../../docs/acceptance/C002U.md). The original image is retained in compose.rollback-c002.yml for explicit rollback only. Do not run historical bootstrap or migration commands against the active service. The following original C002 operator instructions are historical and apply only at that original revision. For current work follow CHECKPOINT.md.

## Historical C002 operator run

Use the exact commit provided for the current checkpoint; never run unreviewed mutable main as root. The C001 checkout is at /opt/tethys-search. The operator fast-forwards to the approved revision and invokes:

```sh
sudo python3 /opt/tethys-search/scripts/c002.py apply
```

The one-shot runner checks target and clean checkout, Docker and disk readiness, runs offline regression tests, deploys pinned Compose, validates actual image/port/memory settings, checks HTML/JSON and provider provenance, restarts core, stops the project and confirms port closure, recreates core and checks again. It records counts, latency, resource snapshot, and a bounded log-error-line count (not a definitive diagnosis) in a root-owned mode-0644 sanitized receipt at /var/lib/tethys-search/acceptance/C002.json. It checks local host-address connectivity, not the C004 remote isolation guarantee. The one-shot command leaves the service loopback-only; if a gate fails, it stops further actions and retains state for diagnosis rather than deleting data or hiding failure. No automatic broad sudo grant or modification to Sentinel.

## Independent verification (no sudo)

After the operator completes the pinned command, the agent uses existing scoped Sentinel authority if valid to run:

```sh
python3 /opt/tethys-search/scripts/c002.py verify
```

This verifies receipt ownership, checkout revision, required gate evidence and a fresh live search and listener check. A failed receipt is printed in sanitized form. It does not inspect Docker as an unprivileged user or grant access to Docker. If authorization has expired, ask only for a new read-only verification session (or the operator can run the same verify command and provide output).

The bootstrap creates a local random secret and copies the tracked nonsecret template to /etc/tethys-search/standard. It refuses to overwrite different settings. The secret file remains outside Git; never print it or run unredacted docker compose config / docker inspect environment output in a relay. Do not commit logs or raw private query responses. Confirm effective listen mapping, actual pinned image, runtime error logs (redact before publishing), fixed-query engine counts and latency. Verify non-loopback HTTP is unavailable; check independently where authorized. The smoke uses non-sensitive fixed queries and prints counts, not result bodies. A green smoke does not mean all upstream engines are healthy.

Restart core and re-run smoke; verify state and secret unchanged. Stop with `sudo docker compose -f deploy/searxng/compose.yml down` (retain volume/config); confirm port closed, then bring up again. Never use down -v or delete local config unless explicitly authorized. For version changes, review the new digest, run the same acceptance tests, and restore the preceding Compose version if necessary. Check local disk before keeping additional image layers.

C002 live checks passed at the recorded deployment revision; see the acceptance report. Future changes require their own gates.
