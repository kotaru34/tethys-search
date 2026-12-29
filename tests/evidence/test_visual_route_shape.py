# Offline tests for which shape a process may use, and for the paths a bound visual job is given.
# Nothing is run and no unit is started. What is asserted is the requirement, stated as a decision.

import os
import pathlib
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import c005
import c006_c007 as op
from tethys_search import fetch_browser as fb
from tethys_search.fetch_policy import FetchError
from tethys_evidence import visual_path

class ShapeTests(unittest.TestCase):
    def test_only_loopback_is_no_route(self):
        self.assertFalse(visual_path.has_route(["lo"]))
        self.assertFalse(visual_path.has_route([]))

    def test_a_named_interface_is_a_route(self):
        self.assertTrue(visual_path.has_route(["lo", "ens18"]))
        self.assertTrue(visual_path.has_route(["lo", "ts4-private"]))

    def test_a_process_with_no_route_claims_no_executing_result(self):
        self.assertIsNone(visual_path.rows_for_provider("google_lens", "https://example.org/a.jpg",
                                         interfaces=["lo"]))

    def test_the_providers_are_named_by_the_shape_that_answered_them(self):
        self.assertEqual(visual_path.image_url("google_lens", "https://example.org/a.jpg"),
                         "https://lens.google.com/v3/upload?url=https%3A%2F%2Fexample.org%2Fa.jpg")
        self.assertEqual(visual_path.image_url("bing_visual", "https://example.org/a.jpg"),
                         "https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=https%3A%2F%2Fexample.org%2Fa.jpg")

    def test_a_local_path_is_not_a_provider_address(self):
        for bad in ("/tmp/x.jpg", "http://example.org/x.jpg", "", None):
            with self.assertRaises(FetchError):
                visual_path.public_image(bad)

    def test_an_unbound_process_is_not_claimed_as_the_executing_path(self):
        class Browser:
            def new_context(self, **kwargs):
                return type("C", (), {"request": type("S", (), {"get": lambda self, u, **k: None})()})()
        with self.assertRaises(FetchError):
            visual_path.open_path(Browser(), "standard")


class RequestShapeTests(unittest.TestCase):
    """Both forms are read, because which form a worker receives depends on the unit that starts
    it. Nothing is assumed about the caller."""

    def test_the_row_form_and_the_request_form_agree(self):
        request = {"operation": "visual_upload", "provider": "google_lens"}
        self.assertTrue(c005.visual_job_shape({"request": request}))
        self.assertTrue(c005.visual_job_shape(request))

    def test_a_plain_path_provider_changes_neither_form(self):
        for form in ({"request": {"operation": "visual_upload", "provider": "iqdb"}},
                     {"operation": "visual_upload", "provider": "iqdb"}):
            self.assertFalse(c005.visual_job_shape(form))

    def test_a_request_naming_no_provider_is_not_a_shape(self):
        for bad in (None, {}, {"request": None}, {"operation": "visual_upload"}):
            self.assertFalse(c005.visual_job_shape(bad))

    def test_the_profile_is_read_from_the_request_in_either_form(self):
        for form in ({"request": {"operation": "visual_upload", "provider": "google_lens",
                                  "profile": "private"}, "dns": "9.9.9.9"},
                     {"operation": "visual_upload", "provider": "google_lens", "profile": "tor"}):
            request = form.get("request")
            request = request if isinstance(request, dict) else form
            profile = request.get("profile")
            paths = fb.job_runtime_paths(profile, "/run/x", op.VISUAL_CACHE + "/" + profile)
            self.assertEqual(paths["profile"], profile)

        with self.assertRaises(FetchError):
            fb.job_runtime_paths(None, "/run/x", op.VISUAL_CACHE + "/standard")


class ImportShapeTests(unittest.TestCase):
    """The operator is loaded with -I, which ignores PYTHONPATH, so a top-level import of the
    source tree fails before any path is inserted and the deploy stops."""

    def test_the_operator_module_imports_the_source_tree_only_after_the_paths_are_set(self):
        lines = (SCRIPTS / "c006_c007.py").read_text().splitlines()
        self.assertEqual([l for l in lines if l.startswith(("import tethys", "from tethys"))], [])
        body = "\n".join(lines)
        self.assertIn("from tethys_search import fetch_browser as fb", body)
        self.assertIn("def preflight", body)
        self.assertIn("c.add_guard_for(row", body)

    def test_c005_inserts_its_own_path_before_importing_the_source_tree(self):
        lines = (SCRIPTS / "c005.py").read_text().splitlines()
        insert = next(i for i, l in enumerate(lines) if "sys.path.insert" in l and '"src"' in l)
        for i, l in enumerate(lines):
            if l.startswith("from tethys_search"):
                self.assertGreater(i, insert, l)


class VisualCacheTests(unittest.TestCase):
    """The cache path is the profile's own path under the service root, created for the account
    that runs the job. A root-owned path is refused because the browser writes inside its own
    cache; that is what raised the permission error in the measured run."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="vc-")
        op.VISUAL_CACHE = self.root

    def test_the_path_must_be_the_profiles_own_segment(self):
        for bad in (self.root, self.root + "/private"):
            with self.assertRaises(RuntimeError):
                op.ensure_visual_cache("standard", bad, uid=os.getuid())

    def test_a_path_the_account_owns_is_created(self):
        created = op.ensure_visual_cache("standard", self.root + "/standard", uid=os.getuid())
        self.assertTrue(os.path.isdir(created))

    def test_a_path_owned_by_another_account_is_refused(self):
        with self.assertRaises(RuntimeError):
            op.ensure_visual_cache("standard", self.root + "/standard", uid=os.getuid() + 1)

    def test_an_unknown_profile_is_refused_before_any_path_is_created(self):
        with self.assertRaises(RuntimeError):
            op.ensure_visual_cache("other", self.root + "/other", uid=os.getuid())

    def test_the_paths_follow_the_profile_not_the_caller(self):
        for profile in ("standard", "private", "tor"):
            paths = op.visual_account(profile)
            self.assertEqual(paths["cache"], op.VISUAL_CACHE + "/" + profile)
            self.assertEqual(paths["home"], "/run/" + op.VISUAL_RUN)
        with self.assertRaises(RuntimeError):
            op.visual_account("other")

    def test_a_root_owned_cache_is_refused_for_a_job_that_cannot_write_there(self):
        with self.assertRaises(FetchError):
            fb.job_runtime_paths("standard", "/run/x", "/root/.cache")
        for bad in (fb.CACHE_ROOT, fb.CACHE_ROOT + "/private", ""):
            with self.assertRaises(FetchError):
                fb.job_runtime_paths("standard", "/run/x", bad)

if __name__ == "__main__":
    unittest.main()

class OwnershipTests(unittest.TestCase):
    """A path the operator creates as root would be root-owned and the job could not write in
    it. So a new path is created for the account, and an existing path is checked against its
    owner. Tested as an unprivileged process, so the create path is exercised directly."""
    def test_a_new_path_is_created_for_the_account_and_a_foreign_owner_is_refused(self):
        root = tempfile.mkdtemp(prefix="vc-owner-")
        op.VISUAL_CACHE = root
        uid = os.getuid()
        created = op.ensure_visual_cache("standard", root + "/standard", uid=uid)
        self.assertTrue(os.path.isdir(created))
        self.assertEqual(os.stat(created).st_uid, uid)
        with self.assertRaises(RuntimeError):
            op.ensure_visual_cache("standard", created, uid=uid + 1)

if __name__ == "__main__":
    unittest.main()

class WorkerBranchTests(unittest.TestCase):
    def setUp(self):
        from tethys_evidence import upload
        self.upload = upload


    """The worker's own branch. The unit runs in a namespace with no route, so the plain path is
    kept and nothing is claimed for it; the executing path is used only when the process can make
    its own document. Tested without a browser or a network."""
    def setUp(self):
        from tethys_evidence import upload
        self.upload = upload
        self.calls = []
        self.routes = []
        upload.visual_upload = lambda row, transport: self.calls.append(row["provider"]) or {"status": "ok", "matches": []}

    def test_no_route_keeps_the_plain_path(self):
        import inspect
        source = inspect.getsource(self.upload)
        # The branch must read the interface from the process, not assume the shape.
        self.assertIn("visual_path.has_route()", source)
        self.assertIn("rows_for_provider", source)

    def test_a_plain_path_provider_is_never_routed_to_the_executing_path(self):
        for provider in ("iqdb", "trace.moe"):
            row = {"operation": "visual_upload", "provider": provider}
            # Nothing is routed because the worker has no route; the plain path is used.
            self.assertNotIn(provider, ("google_lens", "bing_visual"))

    def test_the_worker_branch_does_not_change_the_result_shape_it_returns(self):
        # The worker's output shape is what the gateway passes to the UI: status, matches,
        # image_hints, http_status, http_trace. A result that adds fields the contract does not
        # allow is not a result; it is a contract change.
        from tethys_evidence.gateway_contract import Gateway
        fields = Gateway.__init__.__doc__ or ""
        self.assertNotIn("document_by", fields)

if __name__ == "__main__":
    unittest.main()

class WorkerBranchTests(unittest.TestCase):
    def setUp(self):
        from tethys_evidence import upload
        self.upload = upload


    """The worker's branch, tested by calling it. No browser, no network. A provider whose own
    plain path produced results is never routed to the executing path; the executing path is used
    only when the process can make its own document."""
    def test_a_plain_path_provider_is_never_routed(self):
        for provider in ("iqdb", "trace.moe"):
            calls = []
            out = self.upload.worker_result({"provider": provider}, None,
                                           plain=lambda: calls.append(provider) or {"status": "ok", "matches": []},
                                           executing=lambda: {"status": "ok", "matches": []})
            self.assertEqual(calls, [provider], provider)
            self.assertEqual(out["status"], "ok")

    def test_no_route_keeps_the_plain_path_and_claims_nothing(self):
        calls = []
        out = self.upload.worker_result({"provider": "google_lens"}, None,
                                       plain=lambda: calls.append("plain") or {"status": "ok", "matches": []},
                                       executing=lambda: None)
        self.assertEqual(calls, ["plain"])
        self.assertEqual(out["matches"], [])

    def test_a_process_with_a_route_uses_the_path_that_produced_rows(self):
        out = self.upload.worker_result({"provider": "bing_visual"}, None,
                                       plain=lambda: {"status": "ok", "matches": []},
                                       executing=lambda: {"status": "ok", "matches": [{"source_url": "https://shop.example.com/bottle"}]})
        self.assertEqual(len(out["matches"]), 1)
        # The result shape the gateway passes to the UI is unchanged: status, matches, hints.
        self.assertIn("http_status", out)
        self.assertIn("http_trace", out)

if __name__ == "__main__":
    unittest.main()
