# Offline tests for the visual job's properties. No unit is started, no network is opened. What
# is tested is the requirement, stated as a decision: a visual job needs the browser to make its
# own document, so it gets the profile's exit rather than a namespace with no route. A plain job
# is unchanged.
import unittest

from tethys_search import fetch_browser as fb
from tethys_search.fetch_policy import FetchError
from tethys_search import fetch_policy

class VisualJobTests(unittest.TestCase):
    def test_a_plain_job_keeps_no_route_and_the_broker(self):
        props = fb.job_properties("standard")
        self.assertIn("PrivateNetwork=yes", props)
        self.assertFalse(any("NetworkNamespacePath" in p for p in props))

    def test_a_visual_job_is_bound_to_the_profiles_exit_not_to_no_route(self):
        for profile, ns in (("private", "ts4-private"), ("tor", "ts4-tor")):
            props = fb.job_properties(profile, visual=True, bound_exit=ns)
            self.assertIn("NetworkNamespacePath=/run/netns/" + ns, props)
            self.assertNotIn("PrivateNetwork=yes", props)

    def test_a_visual_job_with_no_known_exit_is_refused_before_any_unit_is_built(self):
        # A profile whose exit is not known cannot be bound, so nothing is claimed for it.
        with self.assertRaises(FetchError):
            fb.job_properties("tor", visual=True, bound_exit=None)

    def test_the_standard_exit_is_the_guarded_route_and_requires_the_guard(self):
        with self.assertRaises(FetchError):
            fb.job_properties("standard", visual=True)
        props = fb.job_properties("standard", visual=True, guard_active=True)
        self.assertNotIn("PrivateNetwork=yes", props)
        # The guard is keyed on the uid, so the browser reaches only what that profile may reach;
        # no namespace property is added for the standard profile.
        self.assertFalse(any("NetworkNamespacePath" in p for p in props))

    def test_a_bound_visual_job_needs_a_cache_the_account_can_read(self):
        # The browser build and the model are looked up through the account's own cache path. A
        # cache belonging to another account is not this path, so the job must be given one it
        # can read; that is stated rather than assumed.
        for good in ("/run/tsfetch-standard/cache", "/var/tmp/pw"):
            paths = fb.job_runtime_paths("standard", good)
            self.assertEqual(paths["XDG_CACHE_HOME"], good)
            self.assertEqual(paths["profile"], "standard")
        with self.assertRaises(FetchError):
            fb.job_runtime_paths("standard", "/root/.cache")
        with self.assertRaises(FetchError):
            fb.job_runtime_paths("standard", "")

    def test_a_visual_job_never_uses_an_exit_belonging_to_another_profile(self):
        props = fb.job_properties("tor", visual=True, bound_exit="ts4-tor")
        joined = " ".join(props)
        self.assertIn("ts4-tor", joined)
        self.assertNotIn("ts4-private", joined)

    def test_the_launch_arguments_match_the_shape_the_properties_create(self):
        # A bound job has a route, so no resolver rule is added. A job with no route keeps it.
        self.assertFalse(any("host-resolver-rules" in a for a in fb.launch_arguments(bound=True)))
        self.assertIn("--host-resolver-rules=MAP * ~NOTFOUND", fb.launch_arguments(bound=False))

if __name__ == "__main__":
    unittest.main()
