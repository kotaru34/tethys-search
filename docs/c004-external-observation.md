# C004 external router observation candidate

The existing C004 local route-withdrawal/SOCKS tests do not establish upstream router behavior. This package adds a separate read-only observer from the reviewed product checkout. It never changes the router, local routes, NICs, firewall, service state or C005 revision. It uses only the existing fixed api.ipify.org and check.torproject.org metadata endpoints. Standard and private run from their verified container; Tor uses the existing Tor SOCKS path. No user payload. It reports whether Standard is distinct from the expected private exit, Private matches the configured expected exit, and Tor reports IsTor. Raw IP addresses, container IDs, config and route details stay local and are not printed.

During an operator-owned maintenance window:

1. Run `sudo python3 -B scripts/c004_external_observe.py --revision <reviewed SHA> --phase baseline` on Search. Preserve the printed session identifier.
2. Operator disables only the intended upstream tunnel/route under an approved maintenance window, then runs the same command with `--phase loss --session <id>`.
3. Restore the router tunnel and run `--phase recovery --session <id>` even if loss failed, to record recovery.

Each phase is bound to the exact reviewed candidate, accepted C005, identical runtime and sequence within one hour. No retries, no secret/user query output. A public HTTP response or unexpected IP during loss is not a successful fail-closed observation; even malformed/uncertain probe failures are not counted as transport denial. Standard must remain reachable. A successful sequence is **only** observed endpoint behavior; absence of successful requests is not absence of packets, DNS or fallback traffic. Router-side packet evidence, reboot/Docker lifecycle, onion coverage, and explicit gateway admission remain required. Do not enable private/Tor payloads based on this report alone. No C009/C010 changes.

Follow-up: classify explicit IPv4 network-unreachable/host-unreachable/connect errno as transport failure, retain certificate errors as inconclusive, and separately report curl SOCKS handshake failure (97). The phase receipt also binds running process PID and start timestamp for each existing container, since a restart does not necessarily change its Docker ID. No process identifiers are emitted. These observations still do not establish absence of network packets or admit private/Tor payloads.
