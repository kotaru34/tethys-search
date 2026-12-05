#!/usr/bin/env bash
# Read-only host snapshot. Run locally on each Proxmox candidate.
# Output may contain private infrastructure details. Do not commit raw output.
set -u
export LC_ALL=C
section() { printf '\n=== %s ===\n' "$1"; }
section "CPU / load / uptime"
lscpu | grep -E '^(Architecture|CPU\(s\)|Model name|Thread\(s\) per core|Core\(s\) per socket|Socket\(s\)|NUMA node\(s\)):' || true
uptime
section "Memory / swap / PSI"
free -h
for f in /proc/pressure/{cpu,memory,io}; do
    if [ -r "$f" ]; then printf '%s\n' "$f"; cat "$f"; fi
done
section "Storage"
df -hT /
lsblk -o NAME,SIZE,TYPE,FSTYPE,ROTA,MOUNTPOINTS
if command -v pvesm >/dev/null; then pvesm status; fi
section "Guests (configured memory is not actual resident memory)"
if command -v qm >/dev/null; then qm list; fi
if command -v pct >/dev/null; then pct list; fi
if command -v pvesh >/dev/null; then
    pvesh get /cluster/resources --type vm --output-format json 2>/dev/null || true
fi
section "NIC / bridges / VLANs"
ip -br link
if command -v bridge >/dev/null; then bridge vlan show; fi
if command -v ovs-vsctl >/dev/null; then ovs-vsctl show; fi
if command -v ethtool >/dev/null; then
    for p in /sys/class/net/*; do
        [ -e "$p/device" ] || continue
        printf '%s\n' "${p##*/}"
        ethtool "${p##*/}" 2>/dev/null | grep -E 'Speed:|Duplex:|Link detected:' || true
    done
fi
section "Short utilization sample"
vmstat 1 5
section "Power supplies (if exposed)"
for p in /sys/class/power_supply/*; do
    [ -r "$p/type" ] || continue
    printf '%s: ' "${p##*/}"; cat "$p/type"
    for f in online status capacity; do
        [ -r "$p/$f" ] && printf '%s=%s\n' "$f" "$(cat "$p/$f")"
    done
done
printf '\nReview actual uptime history, UPS/battery condition, backup target and private VLAN availability separately.\n'
