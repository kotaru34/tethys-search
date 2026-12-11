import unittest
from tethys_quality.profile_acceptance import assess_phase,assess_sequence

class ProfileAcceptanceTests(unittest.TestCase):
    def test_good_sequence_is_not_admission(self):
        healthy={"standard":"distinct_standard","private":"expected_exit","tor":"tor_verified"}
        loss={"standard":"distinct_standard","private":"transport_failed","tor":"transport_failed"}
        rows=[assess_phase("baseline",healthy),assess_phase("loss",loss),assess_phase("recovery",healthy)]
        out=assess_sequence(rows)
        self.assertEqual(out["status"],"observations_match_packet_evidence_pending")
        self.assertFalse(out["private_tor_payload_admission"])
        self.assertEqual(out["router_packet_capture"],"pending")
        self.assertEqual(out["reboot_docker_restart"],"pending")
    def test_http_and_unexpected_exit_are_not_transport_failure(self):
        for state in ("expected_exit","unexpected_exit","http_error_received","invalid_response","probe_unavailable"):
            with self.subTest(state=state):
                row=assess_phase("loss",{"standard":"distinct_standard","private":state,"tor":"transport_failed"})
                self.assertFalse(row["passed"])
    def test_standard_failure_is_inconclusive(self):
        row=assess_phase("loss",{"standard":"transport_failed","private":"transport_failed","tor":"transport_failed"})
        self.assertFalse(row["passed"])
    def test_sequence_order_and_tamper(self):
        healthy={"standard":"distinct_standard","private":"expected_exit","tor":"tor_verified"}
        with self.assertRaises(ValueError):
            assess_sequence([assess_phase("recovery",healthy)])
        row=assess_phase("baseline",healthy)
        self.assertEqual(assess_sequence([row])["status"],"incomplete")
        with self.assertRaises(ValueError):
            assess_sequence([row|{"passed":False}])

    def test_malformed_sequence_rejected(self):
        for rows in ([None],[42],[{"phase":"baseline"}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                assess_sequence(rows)

    def test_socks_handshake_failure_is_distinct_not_packet_proof(self):
        row=assess_phase("loss",{"standard":"distinct_standard","private":"transport_failed","tor":"proxy_failed"})
        self.assertTrue(row["passed"])
        self.assertEqual(row["scope"],"fixed_public_endpoint_observations_only")
        with self.assertRaises(ValueError):
            assess_phase("loss",{"standard":"distinct_standard","private":"proxy_failed","tor":"transport_failed"})

    def test_actual_probe_code_classifies_network_errno_not_tls_error(self):
        import errno
        import io
        import json
        import ssl
        import sys
        import urllib.error
        from contextlib import redirect_stdout
        from pathlib import Path
        from unittest.mock import patch,Mock
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
        from c004_external_observe import EXIT_PROBE
        for reason,want in ((OSError(errno.ENETUNREACH,"network unreachable"),"transport_failed"),
                            (OSError(errno.EHOSTUNREACH,"host unreachable"),"transport_failed"),
                            (ssl.SSLCertVerificationError("certificate failure"),"probe_unavailable")):
            opener=Mock()
            opener.open.side_effect=urllib.error.URLError(reason)
            stream=io.StringIO()
            with patch("urllib.request.build_opener",return_value=opener),redirect_stdout(stream):
                exec(EXIT_PROBE,{})
            self.assertEqual(json.loads(stream.getvalue())["state"],want)
