# Offline tests for the guard of a bound visual job. Nothing is run; what is asserted is the
# shape: same uid, same interface, same denied ranges, DNS for the resolver the browser uses,
# and no port beyond 80/443. A widening beyond the profile is not allowed here.
import ipaddress
import unittest

from tethys_search.fetch_policy import FetchError, visual_guard, network_guard

UID, NIC, DNS = 999, "ens18", "9.9.9.9"

class VisualGuardTests(unittest.TestCase):
    def test_the_guard_is_keyed_on_the_account_uid(self):
        rules = visual_guard(UID, NIC, DNS)
        self.assertIn(f"meta skuid {UID}", rules)
        self.assertNotIn("skuid 1000", rules)

    def test_the_resolver_the_browser_uses_is_accepted_for_the_same_uid(self):
        rules = visual_guard(UID, NIC, DNS)
        self.assertIn("ip daddr 8.8.8.8 udp dport 53 accept", rules)
        # The profile's own DNS is still accepted; nothing replaced it.
        self.assertIn(f"ip daddr {DNS} udp dport 53 accept", rules)

    def test_nothing_is_widened_beyond_the_profile(self):
        plain = network_guard(UID, NIC, DNS)
        visual = visual_guard(UID, NIC, DNS)
        plain_lines = {l.strip() for l in plain.splitlines()}
        visual_lines = {l.strip() for l in visual.splitlines()}
        extra = visual_lines - plain_lines
        # Only the resolver lines may differ.
        for line in extra:
            self.assertIn("dport 53", line, line)
        # The denied ranges, the IPv6 refusal, the local refusal and the ports are unchanged.
        for line in plain_lines:
            if "dport 53" in line and "8.8.8.8" not in line:
                self.assertIn(line, visual_lines)
            elif "nfproto ipv6" in line or "fib daddr type local" in line or "tcp dport { 80, 443 }" in line:
                self.assertIn(line, visual_lines)
            elif "ip daddr {" in line:
                self.assertIn(line, visual_lines)

    def test_scope_rejects_bad_input(self):
        # The interface name is checked as a shape, as the existing guard does; it is not a
        # blacklist. A name that cannot be a device name is refused.
        for bad in (0, -1, "999"):
            with self.assertRaises(FetchError):
                visual_guard(bad, NIC, DNS)
        for bad in ("", "en s18", "en?s18", "x" * 16):
            with self.assertRaises(FetchError):
                visual_guard(UID, bad, DNS)
        with self.assertRaises(FetchError):
            visual_guard(UID, NIC, "not-an-address")

if __name__ == "__main__":
    unittest.main()
