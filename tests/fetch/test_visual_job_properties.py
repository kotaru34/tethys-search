# Offline tests for the visual job's properties. No unit is started, no network is opened. What
# is tested is the requirement, stated as a decision: a visual job needs the browser to make its
# own document, so it gets the profile's exit rather than a namespace with no route. A plain job
# is unchanged.
import pathlib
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
        # A bound job runs as the account uid the guard was written for, not as a dynamic uid.
        for profile, uid, ns in (("private", 997, "ts4-private"), ("tor", 998, "ts4-tor")):
            props = fb.job_properties(profile, uid=uid, visual=True, bound_exit=ns)
            self.assertIn("User=" + str(uid), props)
            self.assertIn("NetworkNamespacePath=/run/netns/" + ns, props)
            self.assertNotIn("PrivateNetwork=yes", props)

    def test_a_visual_job_with_no_known_exit_is_refused_before_any_unit_is_built(self):
        # A profile whose exit is not known cannot be bound, so nothing is claimed for it.
        with self.assertRaises(FetchError):
            fb.job_properties("tor", visual=True, bound_exit=None)

    def test_the_standard_exit_is_the_guarded_route_and_requires_the_guard(self):
        with self.assertRaises(FetchError):
            fb.job_properties("standard", visual=True)
        props = fb.job_properties("standard", uid=999, visual=True, guard_active=True)
        self.assertNotIn("PrivateNetwork=yes", props)
        # The guard is keyed on the uid, so the browser reaches only what that profile may reach;
        # no namespace property is added for the standard profile.
        self.assertFalse(any("NetworkNamespacePath" in p for p in props))

    def test_a_bound_job_is_keyed_on_the_uid_that_makes_requests(self):
        # DynamicUser gives a different uid on every run, so a guard keyed on the static account
        # uid cannot apply to the process that connects. The bound job runs as that uid.
        props = fb.job_properties("private", uid=997, visual=True, bound_exit="ts4-private")
        self.assertIn("User=997", props)
        self.assertNotIn("DynamicUser=yes", props)
        self.assertIn("NetworkNamespacePath=/run/netns/ts4-private", props)
        with self.assertRaises(FetchError):
            fb.job_properties("private", visual=True, bound_exit="ts4-private")

    def test_a_bound_visual_job_needs_a_cache_the_account_can_read(self):
        # Measured: the browser writes inside its own cache path, so a root-owned shared cache
        # failed with a permission error for the job account. The cache must be that profile's own
        # path under the service root, and HOME must be a directory the account owns because the
        # profile directory is created there.
        paths = fb.job_runtime_paths("standard", "/run/tethys-c006-visual",
                                    fb.CACHE_ROOT + "/standard")
        self.assertEqual(paths["HOME"], "/run/tethys-c006-visual")
        self.assertEqual(paths["XDG_CACHE_HOME"], fb.CACHE_ROOT + "/standard")
        self.assertEqual(paths["profile"], "standard")
        for bad in (fb.CACHE_ROOT, fb.CACHE_ROOT + "/private", "/root/.cache", ""):
            with self.assertRaises(FetchError):
                fb.job_runtime_paths("standard", "/run/x", bad)
        # A home outside the unit's own runtime path is refused; a path inside it is the job's own.
        for bad in ("", "/var/tmp/pw", "/var/lib/tethys-search-c005-cache/standard"):
            with self.assertRaises(FetchError):
                fb.job_runtime_paths("standard", bad, fb.CACHE_ROOT + "/standard")
        self.assertEqual(fb.job_runtime_paths("standard", "/run/tethys-c006-visual",
                                             fb.CACHE_ROOT + "/standard")["HOME"],
                         "/run/tethys-c006-visual")

    def test_a_visual_job_never_uses_an_exit_belonging_to_another_profile(self):
        props = fb.job_properties("tor", uid=998, visual=True, bound_exit="ts4-tor")
        joined = " ".join(props)
        self.assertIn("ts4-tor", joined)
        self.assertNotIn("ts4-private", joined)

    def test_the_launch_arguments_match_the_shape_the_properties_create(self):
        # A bound job has a route, so no resolver rule is added. A job with no route keeps it.
        self.assertFalse(any("host-resolver-rules" in a for a in fb.launch_arguments(bound=True)))
        self.assertIn("--host-resolver-rules=MAP * ~NOTFOUND", fb.launch_arguments(bound=False))

if __name__ == "__main__":
    unittest.main()

class SelfSufficientImportTests(unittest.TestCase):
    """A module that imports the source tree before inserting its own path only works when
    another module did the inserting first. The import belongs after the path this module sets."""
    def test_c005_inserts_its_own_path_before_importing_the_source_tree(self):
        lines = (pathlib.Path(__file__).resolve().parents[2] / "scripts" / "c005.py").read_text().splitlines()
        insert = next(i for i, l in enumerate(lines) if "sys.path.insert" in l and '"src"' in l)
        imports = [i for i, l in enumerate(lines) if l.startswith("from tethys_search")]
        self.assertTrue(imports, "the module must import what it uses")
        for i in imports:
            self.assertGreater(i, insert, lines[i])

if __name__ == "__main__":
    unittest.main()

class AccountPathTests(unittest.TestCase):
    """The paths belong to the account that runs the job. A shared cache root was refused for a
    write the browser performs itself, so a path that is the root itself, or belongs to another
    account, is refused here rather than as a permission error later."""
    def test_a_path_under_the_service_root_belongs_to_the_profile(self):
        for profile in ("standard", "private", "tor"):
            paths = fb.job_runtime_paths(profile, "/run/x", fb.CACHE_ROOT + "/" + profile)
            self.assertEqual(paths["XDG_CACHE_HOME"], fb.CACHE_ROOT + "/" + profile)
            self.assertEqual(paths["profile"], profile)

    def test_the_shared_root_itself_is_not_a_profile_path(self):
        with self.assertRaises(FetchError):
            fb.job_runtime_paths("standard", "/run/x", fb.CACHE_ROOT)

    def test_another_accounts_path_is_not_used(self):
        with self.assertRaises(FetchError):
            fb.job_runtime_paths("standard", "/run/x", fb.CACHE_ROOT + "/private")
        with self.assertRaises(FetchError):
            fb.job_runtime_paths("private", "/root/.cache", fb.CACHE_ROOT + "/private")

if __name__ == "__main__":
    unittest.main()
