# C004 — IPv4-only private egress and Tor

## Boundary and deployment

This stage adds two private, host-local worker instances of the accepted SearXNG image. Standard Compose, existing Caddy, existing AI TLS ingress, host routing, PVE and upstream routers are not reconfigured. No additional VM, Caddy, database or LLM. No public private/Tor API is exposed yet: the future authenticated profile gateway must bind callers to the requested worker (C008); until then only root on the Search guest can reach candidate worker HTTP endpoints.

```mermaid
flowchart LR
  S[Existing standard SearXNG] --> N1[Existing standard NIC]
  H[Local root only] --> P[Private worker / Docker none]
  H --> T[Tor worker / Docker none]
  P --> F[Dedicated uplink namespace / scoped NAT]
  T --> X[Tor SOCKS only]
  X --> F
  F --> N2[Unmanaged dedicated NIC]
  N2 --> R[Existing private routing domain]
  R --> V[Existing VPS tunnel exit]
```

All network addresses in examples are synthetic. The four veth /30 links are selected from a reserved benchmark range; preflight refuses host route overlap. Private and Tor workers are initially launched in Docker network mode none with a blocked entrypoint; only after rules, NIC move, DNS/exit checks and Tor bootstrap does the runtime release them. Application containers have no NET_ADMIN or NET_RAW, no host network, no host Docker socket, no published port, no Docker log driver, 1024 MiB RAM each, memory+swap capped to the same limit, separate randomly generated secrets, and 64 MiB tmpfs caches. Tor runs as the dedicated Debian Tor account in the uplink namespace, with a 512 MiB service cap shared with its supervisor. Tor guard state is separate and retained; application writable layers are ephemeral but not a secure-erasure guarantee.

- Private: public IPv4 TCP 80/443 only; direct DNS TCP/UDP 53 to exactly one explicitly selected public IPv4 resolver through the private NIC. Internal, loopback, link-local, special-use, transit, overlay and extra protected IPv4 ranges rejected before egress. Separate worker and uplink nftables checks.
- Tor: no default route and no direct DNS. Only Tor SOCKS on the directly connected veth is reachable; remote DNS via socks5h, SafeSocks, no direct DNS port, no IPv6 exits. Tor transport itself rides the private NIC. Tor has no host network access. SOCKS is not exposed to the host or standard clients.
- IPv6: deliberately unsupported. Worker/uplink namespaces disable IPv6 and reject IPv6 traffic; existing standard Docker network must already be IPv4-only and receives a scoped IPv6 filter. No VM-wide or router IPv6 changes. Future model-facing tools must report an explicit unsupported/blocked error rather than use IPv6 or change profiles.
- Host access to candidate cores is root-only and cannot forward through the host veth links. No application-level authentication is exposed to remote peers yet.
- Both private/Tor worker runtimes retain the accepted Google deferral; explicit engine inventory, no image proxy. Ahmia is loaded only for Tor; provider/search and onion availability are not guaranteed. Known unresolved C003 tech/video/packages quality is not silently declared fixed.
- This is network-layer isolation, **not complete arbitrary-URL/Chromium SSRF enforcement**. C005 must add URL, redirect, DNS rebinding and subresource checks. Do not send private user payloads to these candidates until the external router gate and gateway authorization are accepted.

## Essential upstream trust boundary

The private second NIC must connect to an existing **fail-closed** private routing domain using the existing tunnel to a VPS. The VM has no route between this namespace and the standard NIC. It cannot prevent an external router from choosing an ordinary WAN default route if that router is misconfigured. Operator confirms its existing kill-switch policy and expected VPS IPv4; the runner refuses if the expected VPS exit equals the measured standard exit, or the observed private exit differs. These probes are fixed public metadata requests to api.ipify.org and check.torproject.org, not actual user queries. A successful IP check does not prove a future remote router failure. Controlled tunnel-down/route withdrawal at the router and packet evidence remain separate operator-owned acceptance gates; do not interrupt a shared production tunnel without an approved maintenance window.

## One-shot operator apply

Connect a second VirtIO NIC to the intended existing private network in PVE. The guest NIC must be down, unenslaved, unmanaged, with no addresses/routes and link MTU at least the selected path MTU; do not reuse the standard or management NIC. No DHCP or guessed gateway. Provide the actual static transit IPv4/prefix, gateway IPv4, public DNS IPv4 reachable through VPS, expected VPS public IPv4, private path MTU (default 1400), and optional additional internal publicly numbered CIDRs. Reserve the candidate address in the operator inventory/DHCP configuration first. The runner uses iputils-arping DAD before assigning the candidate address and requires a gateway ARP response; a silent offline device or filtered ARP cannot prove an address is unallocated. All veth links and the uplink default route receive the same path MTU; the original NIC link MTU is not changed. These values stay in root-only state and are never committed. The interactive runner lists interface names and prompts for values:

```sh
sudo python3 scripts/c004.py apply
```

Use the reviewed exact commit with the root-owned checkout; do not bypass the preflight. Alternatively create a private root-owned JSON outside Git and supply `--config /absolute/path`. Keys: nic, address, gateway, dns, expected_exit, optional mtu (integer, default 1400), blocked_public (list), router_fail_closed_confirmed (boolean true). The runner requires the successful C003 edge receipt, standard fingerprint, IPv4 bridge, sufficient RAM/disk, valid dedicated NIC and collision-free namespace/link names. It installs Debian Tor only if missing, masks its default service before package installation to prevent unisolated startup, and refuses pre-existing active Tor. It installs iputils-arping if missing and checks its implementation before using DAD. Package installation may leave the package and masks on rollback; no other services are disabled. The exact already-pulled SearXNG image is reused; no Docker image pull or production restart.

The managed service is versioned outside the checkout; root-only config and evidence are retained. Apply starts the profiles, checks distinct exits, local routes, direct Tor/DNS denial, internal access denial, local route withdrawal and recovery, simulated SOCKS failure, accepted engine inventory and fixed search probes. No automatic provider fallback or user payload tests. The standard container identity, settings and secret are checked unchanged. Success status is `local_ready_external_router_test_pending`, not full privacy acceptance. Receipt: `/var/lib/tethys-search/acceptance/C004.json`.

```sh
sudo python3 scripts/c004.py verify
sudo python3 scripts/c004.py rollback
```

Rollback stops and disables only C004, removes its two containers, scoped nft tables, veth pairs and namespaces, returns the dedicated NIC to its original unconfigured/down state and retains protected config, receipt, Tor guard data and installed packages. The standard service is not stopped or recreated. Failed startup records a sanitized stage/label, attempts scoped cleanup and does not retry blindly. Do not manually flush the firewall or delete live state. Unexpected daemon crash or failed cleanup requires operator review; reboot/Docker restart behavior is explicitly unverified until a maintenance test.

## Tests

Offline policy tests and real synthetic namespace/Docker fixture use a locally assembled static BusyBox image, an isolated veth fake uplink, fake HTTP/DNS and SOCKS TCP listener, nftables, and packet capture. They verify the namespace wiring, DNS/NAT, host-only access, route loss, source restrictions, MTU propagation, ARP duplicate detection and Tor config parser without accessing the Internet or real Tor. Live tests verify actual pinned SearXNG, selected DNS/expected exit and Tor transport. Neither synthetic nor local VM tests prove the external router's tunnel-loss behavior; actual public provider coverage and onion performance are separate. No claims of anonymity or privacy beyond measured and documented boundaries.

## Guarded recovery of the first live attempt

The operator's first live receipt at 4740aba045f99841b367af6dc9740b51492349c6 passed local routing, distinct exits, Tor, MTU and local loss/recovery tests, then failed at the private core HTTP probe. The previous runner stopped C004 and retained state. Do not rerun apply over that state. At the reviewed recovery revision, run `sudo python3 scripts/c004.py retry` from the exact checkout. The command accepts only that recorded failed attempt, checks retained runtime/config and secret shape, preserves network parameters and credentials, and archives the prior receipt. It accounts for the upstream container entrypoint's ownership of mounted settings under root-private parent directories. The runner records sanitized HTTP status, curl exit, response content classification, latency and worker running/exit/OOM state. The search gates now use POST and execute before and after the network-loss tests. This is diagnostic recovery, not proof of an HTTP root-cause fix. If a gate fails, retain the receipt and do not retry automatically. No live payload or raw application log is exported.

## Supervisor readiness and orphan recovery

The first live failure was diagnosed from systemd journal and process inventory: Tor became the service main PID and triggered readiness before the supervisor released the workers. The original stop killed the supervisor and left the managed namespaces/containers and second NIC behind. The recovery command now recognizes that exact retained attempt and validates the orphan topology before cleanup; no arbitrary process kills or global firewall changes. The service uses main-only notification, hides the notification socket from all descendants and sends READY directly from the supervisor after both workers respond. A root-owned persistent marker and independent ExecStopPost allow cleanup after a crash. Cleanup removes only C004 resources, confirms the dedicated NIC is restored down without addresses/routes, and clears the marker only after the clean-start gate passes. A preflight collision without an ownership marker never authorizes cleanup. If cleanup verification fails, retain state for diagnosis. The actual live retry remains a separate acceptance gate.
