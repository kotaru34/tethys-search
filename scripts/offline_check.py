#!/usr/bin/env python3
"""Run the offline suite and emit a machine-readable result without raw traces."""
import contextlib
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEST_ID = re.compile(r"[A-Za-z0-9_.]+\Z")

def safe_id(test):
    name = test.id()
    return name[:160] if TEST_ID.fullmatch(name) else "unidentified_test"

def summary(result):
    return {
        "tests_run": result.testsRun,
        "failures": sorted({safe_id(t) for t, _ in result.failures})[:30],
        "errors": sorted({safe_id(t) for t, _ in result.errors})[:30],
        "failure_count": len(result.failures),
        "error_count": len(result.errors),
        "skipped": len(result.skipped),
        "unexpected_successes": len(result.unexpectedSuccesses),
        "status": "passed" if result.wasSuccessful() and result.testsRun > 0 else "failed",
    }

def main():
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
    with contextlib.redirect_stdout(sys.stderr):
        result = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)
    report = summary(result)
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0 if report["status"] == "passed" else 1

if __name__ == "__main__":
    sys.exit(main())
