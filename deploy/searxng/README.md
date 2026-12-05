# C002 — Standard SearXNG candidate (not yet deployed)

Source: upstream [container installation](https://docs.searxng.org/admin/installation-docker.html), [server settings](https://docs.searxng.org/admin/settings/settings_server.html), [search settings](https://docs.searxng.org/admin/settings/settings_search.html), [UI settings](https://docs.searxng.org/admin/settings/settings_ui.html), [search API](https://docs.searxng.org/dev/search_api.html), and [official GHCR package](https://github.com/searxng/searxng/pkgs/container/searxng). Checked 2026-12-05 against docs 2026.12.4+e734a72f5. The official registry lists the amd64 manifest digest used in Compose. Direct pinned raw source retrieval was unavailable during preparation; verify the image's bundled defaults/config loading during live acceptance. No claim of live compatibility yet.

The first instance is intentionally loopback-only, one core service, 1.5 GiB memory ceiling, bounded local logs, cache volume, no public proxy, limiter or Valkey. This is a private local smoke environment, not the family deployment. Add Valkey, authorization/rate limits, image proxy and external endpoint only at C003. Do not bind to 0.0.0.0. Native private routing and Tor remain C004.

Run from a clean approved repository checkout on the authorized guest:
```sh
sudo bash deploy/searxng/bootstrap.sh
python3 tests/smoke_searxng.py
sudo docker compose -f deploy/searxng/compose.yml ps
sudo docker compose -f deploy/searxng/compose.yml logs --tail=80 core
sudo docker stats --no-stream
sudo ss -lnt
```

The bootstrap creates a local random secret and copies the tracked nonsecret template to /etc/tethys-search/standard. It refuses to overwrite different settings. The secret file remains outside Git; never print it or run unredacted docker compose config / docker inspect environment output in a relay. Do not commit logs or raw private query responses. Confirm effective listen mapping, actual pinned image, runtime error logs (redact before publishing), fixed-query engine counts and latency. Verify non-loopback HTTP is unavailable; check independently where authorized. The smoke uses non-sensitive fixed queries and prints counts, not result bodies. A green smoke does not mean all upstream engines are healthy.

Restart core and re-run smoke; verify state and secret unchanged. Stop with `sudo docker compose -f deploy/searxng/compose.yml down` (retain volume/config); confirm port closed, then bring up again. Never use down -v or delete local config unless explicitly authorized. For version changes, review the new digest, run the same acceptance tests, and restore the preceding Compose version if necessary. Check local disk before keeping additional image layers.

C002 acceptance remains pending until these live checks pass and documented evidence is committed.
