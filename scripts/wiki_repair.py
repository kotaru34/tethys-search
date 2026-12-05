#!/usr/bin/env python3
"""C002W: repair Wikipedia, compare genuine browser search separately."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import pwd
import resource
import signal
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode, urlsplit

import c002 as base
import search_quality as quality

RECEIPT = Path("/var/lib/tethys-search/acceptance/C002W.json")
CANDIDATE = base.DEPLOY / "settings.wikipedia.yml.example"
EXCEPTIONS = quality.EXCEPTIONS
PROVIDERS = {"google": "https://www.google.com/search",
             "duckduckgo": "https://duckduckgo.com/"}
MAX_DOM = 8 * 1024 * 1024

class SearchDOM(HTMLParser):
    """Count only links with a provider's organic-result markup."""
    def __init__(self, provider):
        super().__init__(convert_charrefs=True)
        self.provider = provider
        self.link = None
        self.links = set()
        self.challenge = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        ident = (a.get("id") or "").lower()
        action = (a.get("action") or "").lower()
        if (ident in {"captcha", "recaptcha", "captcha-form", "anomaly-modal"}
                or tag == "form" and any(x in action for x in ("/sorry/", "anomaly.js", "captcha"))
                or tag == "iframe" and "recaptcha" in (a.get("src") or "").lower()):
            self.challenge = True
        if tag == "a":
            href = a.get("href") or ""
            try:
                p = urlsplit(href)
                external = p.scheme in ("https", "http") and bool(p.hostname) and not any(
                    p.hostname == d or p.hostname.endswith("." + d)
                    for d in ("google.com", "duckduckgo.com"))
            except ValueError:
                external = False
            self.link = href if external else None
            if self.provider == "duckduckgo" and self.link and (
                    a.get("data-testid") == "result-title-a" or
                    "result__a" in (a.get("class") or "").split()):
                self.links.add(self.link)
        elif tag == "h3" and self.provider == "google" and self.link:
            self.links.add(self.link)

    def handle_endtag(self, tag):
        if tag == "a":
            self.link = None

def browser_child(provider):
    # This subprocess runs as nobody, with a disposable profile. No stealth,
    # custom fingerprints, proxy, challenge handling, or copied cookies.
    base.require(os.geteuid() != 0 and provider in PROVIDERS, "invalid browser child")
    url = PROVIDERS[provider] + "?" + urlencode({"q": "FreeBSD documentation"})
    home = Path(os.environ["HOME"])
    profile = home / "profile"
    start = time.monotonic()
    with tempfile.TemporaryFile() as output:
        p = subprocess.Popen(
            ["/usr/bin/chromium", "--headless", "--no-first-run",
             "--no-default-browser-check", "--disable-gpu",
             "--user-data-dir=" + str(profile), "--dump-dom", url],
            stdout=output, stderr=subprocess.DEVNULL, start_new_session=True,
            preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_DOM, MAX_DOM)))
        try:
            rc = p.wait(timeout=45)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            return {"provider": provider, "status": "timeout"}
        finally:
            # Dispose of any remaining browser subprocesses in this session.
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        output.seek(0)
        data = output.read(MAX_DOM + 1)
    if rc or not data or len(data) >= MAX_DOM:
        return {"provider": provider, "status": "browser_failed", "exit_code": rc}
    parsed = SearchDOM(provider)
    parsed.feed(data.decode("utf-8", errors="replace"))
    return {"provider": provider,
            "status": "challenge" if parsed.challenge else ("ok" if parsed.links else "no_results"),
            "organic_results": 0 if parsed.challenge else len(parsed.links),
            "elapsed_ms": round((time.monotonic()-start)*1000)}

def browser_probe():
    rows = []
    account = pwd.getpwnam("nobody")
    for provider in PROVIDERS:
        with tempfile.TemporaryDirectory(prefix="tethys-browser-") as home:
            os.chown(home, account.pw_uid, account.pw_gid)
            os.chmod(home, 0o700)
            args = ["runuser", "-u", account.pw_name, "--", "env", "-i",
                    "PATH=/usr/bin:/bin", "HOME="+home, "LANG=C.UTF-8",
                    "XDG_CONFIG_HOME="+home+"/config", "XDG_CACHE_HOME="+home+"/cache",
                    "/usr/bin/python3", str(Path(__file__).resolve()), "browser-child", provider]
            try:
                rows.append(json.loads(base.run(args, timeout=65)))
            except EXCEPTIONS as exc:
                rows.append({"provider": provider, "status": "probe_error",
                             "error_type": type(exc).__name__})
    return rows

def wiki_gate():
    cfg = quality.get_json("/config")
    matches = [e for e in cfg["engines"] if e.get("name") == "wikipedia"]
    base.require(len(matches) == 1 and matches[0].get("enabled") is True,
                 "Wikipedia engine not enabled")
    rows = []
    for ident, text, lang in (("wiki_en", "FreeBSD", "en"),
                              ("wiki_de", "Linux", "de")):
        row = quality.query(ident, text, lang, engine="wikipedia", domain="wikipedia.org")
        quality.individual_gate(row)
        base.require(row["expected_domain"], "missing Wikipedia source")
        rows.append(row)
    return rows

def apply():
    base.RECEIPT = RECEIPT
    base.require(os.geteuid() == 0, "operator sudo required")
    revision = base.check_target()
    report = {"checkpoint": "C002W", "revision": revision, "image": base.image_ref(),
              "status": "in_progress", "google_ddg_accepted": False}
    base.save_receipt(report)
    stage = "preflight"
    changed = False
    try:
        base.run(["/usr/bin/python3", "-m", "unittest", "discover", "-s",
                  str(base.ROOT/"tests"), "-p", "test_*.py"], timeout=45)
        report["offline_tests"] = "passed"
        base.smoke.ready()
        base.inspect_core()
        settings = quality.SETTINGS
        for p in (base.STATE, settings.parent):
            base.require(stat.S_ISDIR(p.lstat().st_mode), "unsafe settings directory")
        st = settings.lstat()
        base.require(stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022, "unsafe settings")
        old, new = settings.read_bytes(), CANDIDATE.read_bytes()
        base.require(old in (quality.BASELINE.read_bytes(), new),
                     "unknown configuration; refuse overwrite")
        secret_hash = base.fingerprint()[0]
        stage = "wikipedia"
        try:
            if old != new:
                changed = True
                quality.replace_settings(new, st)
                base.compose("restart", "core", timeout=120)
            base.smoke.ready()
            base.inspect_core()
            base.require(settings.read_bytes() == new and base.fingerprint()[0] == secret_hash,
                         "configuration drift")
            report["wikipedia"] = {"status": "passed", "queries": wiki_gate()}
            base.require(base.smoke.search(), "baseline general query failed")
            report["settings_sha256"] = hashlib.sha256(new).hexdigest()
        except EXCEPTIONS as exc:
            report["wikipedia"] = {"status": "failed", "error_type": type(exc).__name__}
            if isinstance(exc, base.GateError):
                report["wikipedia"]["reason"] = str(exc)
            if changed:
                quality.replace_settings(old, st)
                base.compose("restart", "core", timeout=120)
                base.smoke.ready()
                base.inspect_core()
                base.require(settings.read_bytes() == old and base.fingerprint()[0] == secret_hash,
                             "rollback failed")
                report["wikipedia"]["rollback"] = "restored"
                changed = False
            else:
                report["wikipedia"]["rollback"] = "not_modified"
        base.save_receipt(report)
        stage = "browser"
        # This is a separate comparison, not a way to turn challenge pages into results.
        # Browser installation is useful for planned C005, but no service starts.
        if not Path("/usr/bin/chromium").is_file():
            base.require(__import__("shutil").disk_usage("/").free >= 4 * 1024**3,
                         "insufficient disk for browser")
            base.run(["apt-get", "update"], timeout=180)
            base.run(["apt-get", "-y", "--no-install-recommends", "install",
                      "chromium", "chromium-sandbox"], timeout=600)
            report["installed_chromium"] = True
        report["browser_version"] = base.run(["/usr/bin/chromium", "--version"])
        report["browser"] = browser_probe()
        base.inspect_core()
        base.require(base.fingerprint()[0] == secret_hash, "secret changed")
        report["status"] = "wikipedia_passed_browser_diagnosed" if (
            report["wikipedia"]["status"] == "passed") else "wikipedia_failed_browser_diagnosed"
        report["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0 if report["wikipedia"]["status"] == "passed" else 1
    except EXCEPTIONS as exc:
        report.update(status="failed", failed_stage=stage, error_type=type(exc).__name__)
        if isinstance(exc, base.GateError):
            report["reason"] = str(exc)
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 1

def verify():
    revision = base.check_target()
    st = RECEIPT.lstat()
    base.require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022
                 and st.st_size <= 16384, "invalid receipt")
    report = json.loads(RECEIPT.read_text())
    base.require(report.get("revision") == revision and report.get("checkpoint") == "C002W",
                 "receipt metadata differs")
    print(json.dumps(report, sort_keys=True), flush=True)
    base.smoke.ready()
    base.nonloopback_closed()
    if report.get("wikipedia", {}).get("status") == "passed":
        base.require(report.get("settings_sha256") == hashlib.sha256(CANDIDATE.read_bytes()).hexdigest(),
                     "settings digest mismatch")
        wiki_gate()
        print("C002W_WIKIPEDIA_INDEPENDENT_OK", flush=True)
        return 0
    return 1

def main():
    if len(sys.argv) == 3 and sys.argv[1] == "browser-child":
        print(json.dumps(browser_child(sys.argv[2]), sort_keys=True))
        return 0
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("apply", "verify"))
    args = parser.parse_args()
    try:
        return apply() if args.action == "apply" else verify()
    except EXCEPTIONS as exc:
        print("C002W_FAILED", type(exc).__name__, flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())
