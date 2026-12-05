#!/usr/bin/env bash
# C002 only. Run as root on the authorized guest. Does not publish overlay ports.
set -euo pipefail
umask 077
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
state=/etc/tethys-search/standard
if [ "$(id -u)" -ne 0 ]; then
    echo "Run with authorized sudo on the search guest." >&2
    exit 1
fi
install -d -m 0700 /etc/tethys-search "$state"
install -d -m 0755 "$state/core-config"
settings="$state/core-config/settings.yml"
secret="$state/secret.env"
if [ -L "$settings" ] || [ -L "$secret" ]; then
    echo "Refusing symlinked runtime configuration" >&2
    exit 1
fi
if [ -e "$settings" ]; then
    cmp -s "$here/settings.yml.example" "$settings" || {
        echo "Existing settings differ; review manually, no overwrite." >&2
        exit 1
    }
else
    install -m 0644 "$here/settings.yml.example" "$settings"
fi
if [ ! -e "$secret" ]; then
    tmp="$(mktemp "$state/.secret.XXXXXX")"
    trap 'rm -f -- "$tmp"' EXIT
    printf 'SEARXNG_SECRET=%s\n' "$(openssl rand -hex 32)" > "$tmp"
    chmod 0600 "$tmp"
    mv -n "$tmp" "$secret"
fi
if [ ! -f "$secret" ] || [ "$(stat -c '%a:%u' "$secret")" != "600:0" ] || ! grep -Eq '^SEARXNG_SECRET=[0-9a-f]{64}$' "$secret"; then
    echo "Invalid secret file, review privately; not displaying it." >&2
    exit 1
fi
cd "$here"
docker compose config --quiet
docker compose pull
docker compose up -d
docker compose ps
