#!/usr/bin/env python3
"""One-shot operator deployment and unprivileged evidence check for C002."""
import argparse
import contextlib
import io
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy/searxng"
STATE = Path("/etc/tethys-search/standard")
RECEIPT = Path("/var/lib/tethys-search/acceptance/C002.json")
PROJECT = "tethys-search-standard"
COMPOSE = ["docker", "compose", "-f", str(DEPLOY / "compose.yml")]
sys.path.insert(0, str(ROOT / "tests"))
import smoke_searxng as smoke

class GateError(RuntimeError):
    pass

def require(condition, label):
    if not condition:
        raise GateError(label)

def run(args, timeout=90):
    # Never relay arbitrary Docker/command stdout or stderr. Only selected fields.
    result = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
    if result.returncode:
        raise GateError(f"{Path(args[0]).name} failed (exit {result.returncode})")
    return result.stdout.strip()

def check_target():
    try:
        target = Path("/etc/tethys-sentinel/target-id").read_text().strip()
    except PermissionError:
        require(os.geteuid() != 0, "root cannot read target ID")
        target = socket.gethostname()
    require(target == "tethys-search", "wrong Sentinel target")
    # The C001 checkout is root-owned. Only trust this exact local checkout,
    # never set a global safe.directory exception.
    for p in (ROOT, ROOT / ".git"):
        st = p.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
                "unsafe checkout ownership")
    git = ["git", "--no-optional-locks", "-c", f"safe.directory={ROOT}", "-C", str(ROOT)]
    require(run(git + ["status", "--porcelain"]) == "", "checkout not clean")
    return run(git + ["rev-parse", "HEAD"])

def image_ref():
    refs = [line.strip().split(": ", 1)[1] for line in
            (DEPLOY / "compose.yml").read_text().splitlines()
            if line.strip().startswith("image: ")]
    require(len(refs) == 1 and "@sha256:" in refs[0], "expected one pinned image")
    return refs[0]

def compose(*args, timeout=90):
    return run(COMPOSE + list(args), timeout=timeout)

def listening():
    lines = run(["ss", "-H", "-ltn", "sport", "=", ":8080"]).splitlines()
    addresses = [line.split()[3] for line in lines if line.strip()]
    require(all(a == "127.0.0.1:8080" for a in addresses), "unexpected port 8080 listener")
    return addresses

def connects(address):
    try:
        with socket.create_connection((address, 8080), timeout=1):
            return True
    except OSError:
        return False

def nonloopback_closed():
    # Local host-address probes; not a remote firewall/route-isolation proof.
    for family in ("-4", "-6"):
        interfaces = json.loads(run(["ip", "-j", family, "addr", "show", "scope", "global"]))
        for iface in interfaces:
            for info in iface.get("addr_info", []):
                if iface.get("ifname") == "lo" or iface.get("ifname", "").startswith(("docker", "br-")):
                    continue
                require(not connects(info["local"]), "non-loopback port reachable")
    listening()

def inspect_core(expected_image=None):
    expected_image = expected_image or image_ref()
    ids = compose("ps", "-q", "core").splitlines()
    require(len(ids) == 1, "expected exactly one running core")
    cid = ids[0]
    def field(fmt):
        return run(["docker", "inspect", "--format", fmt, cid])
    require(field("{{.State.Running}}") == "true", "core not running")
    require(field("{{.Config.Image}}") == expected_image, "unexpected image reference")
    require(field("{{.Image}}") == run(["docker", "image", "inspect", "--format", "{{.Id}}", expected_image]),
            "running image differs from pinned image")
    require(field("{{.HostConfig.Memory}}") == str(1536 * 1024**2), "memory ceiling differs")
    ports = json.loads(field("{{json .NetworkSettings.Ports}}"))
    active = {k: v for k, v in ports.items() if v}
    require(active == {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]},
            "unexpected published ports")
    require(connects("127.0.0.1"), "loopback port not reachable")
    nonloopback_closed()
    return cid

def fingerprint():
    return tuple(hashlib.sha256(p.read_bytes()).digest() for p in
                 (STATE / "secret.env", STATE / "core-config/settings.yml"))

def resources(cid):
    disk = shutil.disk_usage("/")
    meminfo = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, val = line.partition(":")
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            meminfo[key] = int(val.split()[0]) // 1024
    stats = run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", cid])
    logs = subprocess.run(["docker", "logs", "--tail", "100", cid],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, timeout=30)
    require(logs.returncode == 0, "bounded log inspection failed")
    log_error_lines = sum("error" in line.lower() or "traceback" in line.lower()
                          for line in logs.stdout.splitlines())
    # stats contains only memory quantities, no container environment or logs.
    return {"guest_mib": meminfo, "root_free_mib": disk.free // 1024**2,
            "core_memory": stats, "log_error_lines_last_100": log_error_lines}

def save_receipt(data):
    parent = RECEIPT.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    for p in (parent.parent, parent):
        st = p.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
                "unsafe acceptance directory")
        p.chmod(0o755)
    fd, tmp = tempfile.mkstemp(prefix=".C002-", dir=parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(), 0o644)
        os.replace(tmp, RECEIPT)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def query(report, stage, engine=None):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ok = smoke.search(engine)
    row = json.loads(out.getvalue())
    row["stage"] = stage
    report.setdefault("queries", []).append(row)
    print(json.dumps(row, sort_keys=True), flush=True)
    save_receipt(report)
    return ok

def apply():
    require(os.geteuid() == 0, "apply requires operator sudo")
    revision = check_target()
    report = {"checkpoint": "C002", "revision": revision, "image": image_ref(),
              "status": "in_progress", "checks": {}}
    checks = report["checks"]
    save_receipt(report)
    stage = "preflight"
    def passed(label):
        checks[label] = True
        print("PASS", label, flush=True)
        save_receipt(report)
    try:
        require(run(["systemctl", "is-active", "docker"]) == "active", "Docker inactive")
        require(shutil.disk_usage("/").free >= 4 * 1024**3, "less than 4 GiB free disk")
        # No unrelated containers under this Compose project.
        existing = run(["docker", "ps", "-a", "--filter",
                        f"label=com.docker.compose.project={PROJECT}", "--format",
                        '{{.Label "com.docker.compose.service"}}']).splitlines()
        require(all(service == "core" for service in existing), "unexpected existing project service")
        listening()
        run(["python3", "-m", "unittest", "discover", "-s", str(ROOT / "tests"),
             "-p", "test_*.py"], timeout=30)
        passed("preflight_offline_tests")
        stage = "bootstrap"
        run(["bash", str(DEPLOY / "bootstrap.sh")], timeout=600)
        passed("bootstrap")
        stage = "runtime_inspection"
        smoke.ready()
        cid = inspect_core()
        original = fingerprint()
        passed("pinned_image_memory_ports")
        stage = "full_smoke"
        smoke.ready()
        require(query(report, "initial"), "general JSON search failed")
        providers = {}
        for engine in ("google", "bing", "duckduckgo", "brave", "wikipedia"):
            providers[engine] = query(report, "initial", engine)
        report["providers"] = providers
        require(any(providers.values()), "no individual engine returned results")
        passed("html_json_engine_smoke")
        stage = "restart"
        compose("restart", "core")
        smoke.ready()
        require(query(report, "restart"), "general search failed after restart")
        inspect_core()
        require(fingerprint() == original, "runtime configuration changed on restart")
        passed("restart")
        stage = "stop_start"
        compose("down")
        require(not connects("127.0.0.1"), "port still reachable after down")
        passed("stop_port_closed")
        compose("up", "-d", timeout=180)
        smoke.ready()
        require(query(report, "recreate"), "general search failed after recreate")
        cid = inspect_core()
        require(fingerprint() == original, "runtime configuration changed after recreate")
        passed("recreate")
        stage = "final"
        report["resources"] = resources(cid)
        report["status"] = "passed"
        report["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0
    except (GateError, OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as exc:
        report["status"] = "failed"
        report["failed_stage"] = stage
        report["error_type"] = type(exc).__name__
        # GateError messages are controlled labels. Do not emit arbitrary exception data.
        if isinstance(exc, GateError):
            report["reason"] = str(exc)
        save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        print("Stopped at failed gate; retained state for diagnosis. No automatic retry.", flush=True)
        return 1

def verify():
    revision = check_target()
    st = RECEIPT.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
            "untrusted receipt")
    require(st.st_size <= 16384, "receipt exceeds limit")
    report = json.loads(RECEIPT.read_text())
    require(report.get("revision") == revision, "receipt revision differs from checkout")
    require(report.get("checkpoint") == "C002" and report.get("image") == image_ref(),
            "receipt metadata differs")
    if report.get("status") != "passed":
        print(json.dumps(report, sort_keys=True), flush=True)
        raise GateError("operator deployment not passed")
    expected = {"preflight_offline_tests", "bootstrap", "pinned_image_memory_ports",
                "html_json_engine_smoke", "restart", "stop_port_closed", "recreate"}
    require(all(report.get("checks", {}).get(k) is True for k in expected), "missing gate evidence")
    smoke.ready()
    require(smoke.search(), "independent general JSON search failed")
    nonloopback_closed()
    print(json.dumps(report, sort_keys=True), flush=True)
    print("C002_INDEPENDENT_SMOKE_OK", flush=True)
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("apply", "verify"))
    args = parser.parse_args()
    try:
        return apply() if args.action == "apply" else verify()
    except (GateError, OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print("C002_FAILED", str(exc) if isinstance(exc, GateError) else type(exc).__name__, flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())
