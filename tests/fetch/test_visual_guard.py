# Offline tests for the guard of a bound visual job. Nothing is run; what is asserted is the
# shape: same uid, same interface, same denied ranges, no IPv6, no local destinations, only DNS
# and 80/443, plus the resolver the caller names. The resolver is passed, never assumed, so a
# call without it is refused.
import os
import pathlib
import unittest

from tethys_search import fetch_policy
from tethys_search.fetch_policy import FetchError, network_guard, visual_guard

UID, NIC, DNS, RESOLVER = 999, "ens18", "9.9.9.9", "8.8.8.8"

def lines(rules):
    return {l.strip() for l in rules.splitlines()}

class VisualGuardTests(unittest.TestCase):
    def test_the_guard_is_keyed_on_the_account_uid(self):
        rules = visual_guard(UID, NIC, DNS, resolvers=[RESOLVER])
        self.assertIn(f"meta skuid {UID}", rules)
        self.assertNotIn("skuid 1000", rules)

    def test_the_resolver_the_browser_uses_is_accepted_for_the_same_uid(self):
        rules = visual_guard(UID, NIC, DNS, resolvers=[RESOLVER])
        for proto in ("udp", "tcp"):
            self.assertIn(f'meta skuid {UID} oifname "{NIC}" ip daddr {RESOLVER} {proto} dport 53 accept', rules)
        # The profile's own DNS is still accepted; nothing replaced it.
        for kind in ("udp", "tcp"):
            self.assertIn(f'meta skuid {UID} oifname "{NIC}" ip daddr {DNS} {kind} dport 53 accept', rules)

    def test_the_difference_from_the_existing_guard_is_the_resolver_alone(self):
        names = [RESOLVER, "1.1.1.1"]
        plain = lines(network_guard(UID, NIC, DNS))
        visual = lines(visual_guard(UID, NIC, DNS, resolvers=names))
        extra = visual - plain
        # One line per protocol for each named resolver, and nothing else.
        self.assertEqual(len(extra), 2 * len(names))
        self.assertEqual({l.split("ip daddr ")[1].split(" ")[0] for l in extra}, set(names))
        # Each added line is one resolver and one protocol.
        for line in extra:
            parts = line.split()
            self.assertIn(parts[parts.index("daddr") + 1], names)
            self.assertIn(parts[parts.index("daddr") + 2], {"udp", "tcp"})
            self.assertIn("dport 53", line)
        # Each added line names one of the resolvers that were passed, the same uid, the same
        # interface, and DNS only. No other address or port may appear among them.
        named = {RESOLVER, "1.1.1.1"}
        for line in extra:
            self.assertIn(f"skuid {UID}", line)
            self.assertIn(f'oifname "{NIC}"', line)
            self.assertIn("dport 53", line)
            self.assertIn(line.split("ip daddr ")[1].split(" ")[0], named)
        # Everything else is unchanged, including the rejected ranges and the ports.
        for line in plain:
            self.assertIn(line, visual, line)

    def test_nothing_is_widened_beyond_the_profile(self):
        visual = visual_guard(UID, NIC, DNS, resolvers=[RESOLVER])
        for line in lines(visual):
            if "dport" in line and "dport 53" not in line:
                self.assertIn("tcp dport { 80, 443 }", line)
        self.assertIn("meta nfproto ipv6 counter reject", visual)
        self.assertIn("fib daddr type local counter reject", visual)
        self.assertIn("counter reject", visual)

    def test_a_call_without_a_named_resolver_refuses_rather_than_assuming_one(self):
        for bad in (None, (), []):
            with self.assertRaises(FetchError):
                visual_guard(UID, NIC, DNS, resolvers=bad)

    def test_scope_rejects_bad_input(self):
        # The interface name is checked as a shape, as the existing guard does; it is not a
        # blacklist. A name that cannot be a device name is refused.
        for bad in (0, -1, "999"):
            with self.assertRaises(FetchError):
                visual_guard(bad, NIC, DNS, resolvers=[RESOLVER])
        for bad in ("", "en s18", "en?s18", "x" * 16):
            with self.assertRaises(FetchError):
                visual_guard(UID, bad, DNS, resolvers=[RESOLVER])
        for bad in ("not-an-address", "127.0.0.1", ""):
            with self.assertRaises(FetchError):
                visual_guard(UID, NIC, DNS, resolvers=[bad])

if __name__ == "__main__":
    unittest.main()

class SystemResolverTests(unittest.TestCase):
    def test_a_resolver_is_read_from_the_file_not_from_an_answer(self):
        import tempfile, os
        path = tempfile.mktemp()
        open(path, "w").write("nameserver 8.8.8.8 1.1.1.1\n# nameserver 9.9.9.9 commented\n")
        # Only the first value on a nameserver line is a nameserver; a comment is not one. Each
        # entry carries whether it is a local destination, because that decides where the guard
        # places the exception.
        self.assertEqual(fetch_policy.system_resolvers(path), (("8.8.8.8", False),))

        os.unlink(path)

    def test_no_named_resolver_is_refused_rather_than_assumed(self):
        import tempfile
        path = tempfile.mktemp()
        open(path, "w").write("# nothing here\nsearch local\n")
        with self.assertRaises(FetchError):
            fetch_policy.system_resolvers(path)

    def test_a_stub_resolver_is_read_as_a_local_destination_and_stays_a_resolver(self):
        # A stub resolver is not a public address. Read as an address it fails the public check,
        # and the guard's local-destination deny would stop the browser from resolving at all;
        # that is what was measured for the same account.
        import tempfile
        path = tempfile.mktemp()
        open(path, "w").write("nameserver 127.0.0.53\n")
        self.assertEqual(fetch_policy.system_resolvers(path), (("127.0.0.53", True),))
        rules = fetch_policy.visual_guard(UID, NIC, DNS, resolvers=fetch_policy.system_resolvers(path))
        self.assertIn(f'ip daddr 127.0.0.53 udp dport 53 accept', rules)
        order = [l.strip() for l in rules.splitlines() if l.strip()]
        deny = min(i for i, x in enumerate(order) if "fib daddr type local" in x)
        self.assertLess(order.index([l for l in order if "127.0.0.53" in l][0]), deny)

if __name__ == "__main__":
    unittest.main()

class JobWiringTests(unittest.TestCase):
    """The guard the job gets must match the shape the job runs with. A visual job resolves
    through its own nameservers; a job with no route is served through the broker and the plain
    guard is enough. Tested without starting a unit."""
    def test_a_visual_job_is_bound_and_gets_the_guard_for_a_bound_browser(self):
        import sys, os
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
        import c005 as c
        # Only a provider whose path needs the browser to make its own document changes the
        # shape. A request naming no provider is not a shape, and a plain-path provider keeps
        # the plain guard.
        self.assertTrue(c.visual_job_shape({"request": {"operation": "visual_upload",
                                                        "provider": "google_lens"}}))
        self.assertTrue(c.visual_job_shape({"request": {"operation": "visual_upload",
                                                        "provider": "bing_visual"}}))
        self.assertFalse(c.visual_job_shape({"request": {"operation": "pdf_text"}}))
        self.assertFalse(c.visual_job_shape({"request": {"operation": "visual_upload",
                                                        "provider": "iqdb"}}))
        self.assertFalse(c.visual_job_shape({"request": {"operation": "visual_upload"}}))
        # The resolver is read from the file the process actually reads; nothing is assumed.
        import tempfile
        path = tempfile.mktemp()
        open(path, "w").write("nameserver 8.8.8.8\n")
        rules = c.visual_guard(999, "ens18", "9.9.9.9", resolvers=c.system_resolvers(path))
        self.assertIn('meta skuid 999 oifname "ens18" ip daddr 8.8.8.8 udp dport 53 accept', rules)
        # A plain job keeps the plain guard.
        self.assertNotIn("8.8.8.8", c.network_guard(999, "ens18", "9.9.9.9"))
        os.unlink(path)

    def test_visual_shape_is_read_from_the_request_not_from_the_caller_intent(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
        import c005 as c
        for bad in (None, {}, {"request": None}, {"operation": "visual_upload"}):
            self.assertFalse(c.visual_job_shape(bad))

if __name__ == "__main__":
    unittest.main()

class PreflightTests(unittest.TestCase):
    """The local preflight loads the actual installed operator and calls this. If the helper is
    not reachable through the operator as the deployed code uses it, the deploy fails here
    instead of at runtime, and the rollback basis is untouched."""
    def test_the_shape_decision_is_reachable_through_the_operator(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
        import c006_c007 as op
        import c005
        self.assertTrue(c005.visual_job_shape({"request": {"operation": "visual_upload",
                                                           "provider": "google_lens"}}))
        self.assertFalse(c005.visual_job_shape({"request": {"operation": "visual_upload",
                                                            "provider": "iqdb"}}))
        # Both call sites use one decision function, so the rules cannot disagree between the
        # unit that starts a visual job and the unit that starts the upload.
        import tempfile
        path = tempfile.mktemp()
        open(path, "w").write("nameserver 8.8.8.8\n")
        visual = c005.guard_rules_for({"request": {"operation": "visual_upload",
                                                    "provider": "google_lens"}},
                                      999, "ens18", "9.9.9.9", (), path)
        plain = c005.guard_rules_for({"request": {"operation": "visual_upload",
                                                   "provider": "iqdb"}},
                                     999, "ens18", "9.9.9.9", (), path)
        self.assertIn("ip daddr 8.8.8.8 udp dport 53 accept", visual)
        self.assertNotIn("8.8.8.8", plain)
        self.assertEqual(plain, c005.network_guard(999, "ens18", "9.9.9.9"))
        self.assertIn("add_guard_for", dir(c005))
        source = open(str(pathlib.Path(__file__).resolve().parents[2] / "scripts" / "c006_c007.py")).read()
        self.assertIn("c.add_guard_for(row", source)
        os.unlink(path)

if __name__ == "__main__":
    unittest.main()

class ShadowingTests(unittest.TestCase):
    """A parameter that shares a name with the function it calls is not the same as that
    function; the decision would call None. The path is named separately and defaults to the
    file the process reads."""
    def test_the_decision_calls_the_function_not_its_parameter(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
        import c005
        row = {"request": {"operation": "visual_upload", "provider": "google_lens"}}
        rules = c005.guard_rules_for(row, 999, "ens18", "9.9.9.9", ())
        self.assertIn("9.9.9.9", rules)
        # A named path is used as given, not the default.
        import tempfile
        path = tempfile.mktemp()
        open(path, "w").write("nameserver 1.1.1.1\n")
        named = c005.guard_rules_for(row, 999, "ens18", "9.9.9.9", (), path)
        self.assertIn("ip daddr 1.1.1.1", named)
        self.assertNotIn("8.8.8.8", named)
        # A plain-path request never reaches the resolver branch.
        plain = c005.guard_rules_for({"request": {"operation": "visual_upload", "provider": "iqdb"}},
                                     999, "ens18", "9.9.9.9", (), path)
        self.assertNotIn("1.1.1.1", plain)
        os.unlink(path)

if __name__ == "__main__":
    unittest.main()

class OneDefinitionTests(unittest.TestCase):
    """A rule stated in two places can drift apart. The request form is read by one function and
    both call sites use it."""
    def test_c006_uses_the_definition_from_c005(self):
        path = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "c006_c007.py"
        source = path.read_text()
        self.assertNotIn("def request_of(row):", source)
        self.assertIn("c.request_of(row)", source)
        self.assertIn("import c005", source)

    def test_the_read_of_the_request_is_the_same_for_both_forms(self):
        import c005
        for form, expected in (({"request": {"operation": "visual_upload"}}, {"operation": "visual_upload"}),
                               ({"operation": "visual_upload"}, {"operation": "visual_upload"}),
                               (None, {}), ("text", {})):
            self.assertEqual(c005.request_of(form), expected)

if __name__ == "__main__":
    unittest.main()
