"""Offline tests for operator deployment gates; no Docker or network required."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("c002", Path(__file__).resolve().parents[1] / "scripts/c002.py")
c002 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c002)

class OperatorTests(unittest.TestCase):
    def test_listener_gate(self):
        for address, accepted in (("127.0.0.1:8080", True), ("0.0.0.0:8080", False),
                                  ("[::]:8080", False), ("*:8080", False)):
            with self.subTest(address=address), patch.object(c002, "run",
                    return_value=f"LISTEN 0 4096 {address} 0.0.0.0:*"):
                if accepted:
                    self.assertEqual(c002.listening(), [address])
                else:
                    with self.assertRaises(c002.GateError):
                        c002.listening()

    def test_image_reference_is_pinned(self):
        self.assertRegex(c002.image_ref(), r"^ghcr\.io/searxng/searxng(?::[^@]+)?@sha256:[0-9a-f]{64}$")

    def test_inspect_rejects_exposure_and_memory_drift(self):
        def fake_run(args, timeout=90):
            return {
                "{{.State.Running}}": "true",
                "{{.Config.Image}}": c002.image_ref(),
                "{{.Image}}": "sha256:example",
                "{{.Id}}": "sha256:example",
                "{{.HostConfig.Memory}}": memory,
                "{{json .NetworkSettings.Ports}}": json.dumps(ports),
            }[args[args.index("--format") + 1]]
        cases = [
            (str(1536 * 1024**2), {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}, True),
            ("0", {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}, False),
            (str(1536 * 1024**2), {"8080/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"}]}, False),
        ]
        for memory, ports, accepted in cases:
            with self.subTest(memory=memory, ports=ports), patch.object(c002, "compose", return_value="cid"), patch.object(c002, "run", side_effect=fake_run), patch.object(c002, "connects", return_value=True), patch.object(c002, "nonloopback_closed"):
                if accepted:
                    self.assertEqual(c002.inspect_core(), "cid")
                else:
                    with self.assertRaises(c002.GateError):
                        c002.inspect_core()

    def test_query_keeps_counts_not_payloads(self):
        def fake_search(engine):
            print(json.dumps({"test": engine, "valid_results": 3, "elapsed_ms": 42, "status": "ok"}))
            return True
        report = {}
        with patch.object(c002.smoke, "search", side_effect=fake_search), patch.object(c002, "save_receipt") as save, contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(c002.query(report, "initial", "google"))
            self.assertEqual(report["queries"][0]["valid_results"], 3)
            self.assertEqual(report["queries"][0]["stage"], "initial")
            save.assert_called_once_with(report)

    def test_nonloopback_connection_fails(self):
        interfaces = [{"ifname": "ens18", "addr_info": [{"local": "192.0.2.2"}]}]
        with patch.object(c002, "run", return_value=json.dumps(interfaces)), patch.object(c002, "connects", return_value=True):
            with self.assertRaises(c002.GateError):
                c002.nonloopback_closed()

if __name__ == "__main__":
    unittest.main()
