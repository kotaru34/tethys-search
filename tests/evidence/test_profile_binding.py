# Offline tests for the profile binding. No browser, no network. What is tested is that the
# parts of one profile cannot be mixed with another's, and that a bound exit cannot be used
# with an identity taken through a different one.
import unittest

from tethys_search.fetch_policy import FetchError
from tethys_evidence import guard, profile_binding as pb

TRANSIT = {"standard": {"profile": "standard", "host": "198.19.240.2"},
           "private": {"profile": "private", "host": "198.19.240.9"},
           "tor": {"profile": "tor", "host": "198.19.240.13", "port": 9050}}

def session():
    return type("S", (), {"get": lambda self, u, **k: None})()

class BindingTests(unittest.TestCase):
    def test_a_profile_reaches_the_network_through_its_own_transit(self):
        for name in ("private", "tor"):
            option = pb.proxy_option(name, TRANSIT[name])
            self.assertTrue(option["server"].startswith("socks5h://"))
            self.assertIn(TRANSIT[name]["host"], option["server"])

    def test_a_transit_from_another_profile_is_refused(self):
        with self.assertRaises(FetchError):
            pb.proxy_option("tor", TRANSIT["private"])

    def test_a_bound_exit_requires_the_identity_to_be_taken_through_it(self):
        # A proxy without the exit lookup is the mismatch the providers read. It is not allowed
        # quietly here.
        with self.assertRaises(FetchError):
            pb.launch_options("tor", TRANSIT["tor"], geoip=False)
        launch = pb.launch_options("tor", TRANSIT["tor"])
        self.assertIs(launch["geoip"], True)

    def test_the_guard_and_the_binding_name_the_same_profile(self):
        on_route = pb.guard_for("tor", session())
        launch = pb.launch_options("tor", TRANSIT["tor"])
        self.assertEqual(pb.check("tor", launch, on_route)["profile"], "tor")
        other = pb.guard_for("private", session())
        with self.assertRaises(FetchError):
            pb.check("tor", launch, other)

    def test_a_port_out_of_range_is_refused_before_any_connection(self):
        with self.assertRaises(FetchError):
            pb.proxy_option("tor", {"profile": "tor", "host": "198.19.240.13", "port": 0})

    def test_an_unknown_profile_is_refused_by_every_part(self):
        for bad in ("other", "", None):
            with self.assertRaises(FetchError):
                pb.proxy_option(bad, {"profile": bad, "host": "x"})
            with self.assertRaises(FetchError):
                pb.guard_for(bad, session())
            with self.assertRaises(FetchError):
                pb.check(bad, {"proxy": {"server": "socks5h://x:9050"}},
                         guard.handler(session(), "standard"))

    def test_the_worker_copy_resolves_only_from_its_own_profile(self):
        # A resolver built for one profile must not answer for another; the address rules are
        # the profile's own.
        for name in ("standard", "private", "tor"):
            self.assertEqual(guard.resolver(session(), name).profile, name)

if __name__ == "__main__":
    unittest.main()

class NamespaceBindingTests(unittest.TestCase):
    def test_a_namespace_exit_is_the_profile_itself(self):
        launch = pb.namespace_option("private", "private")
        on_route = pb.guard_for("private", session())
        checked = pb.check("private", dict(launch, geoip=True), on_route)
        self.assertEqual(checked["exit"], "namespace")
        self.assertEqual(checked["profile"], "private")

    def test_a_namespace_from_another_profile_is_refused(self):
        with self.assertRaises(FetchError):
            pb.namespace_option("tor", "private")

    def test_a_binding_with_no_exit_is_not_a_binding(self):
        with self.assertRaises(FetchError):
            pb.check("private", {"geoip": True}, pb.guard_for("private", session()))
