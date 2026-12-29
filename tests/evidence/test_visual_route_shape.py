# Offline tests for which shape a process may use. Nothing is run. A process with only the
# loopback interface cannot make a document, so it cannot claim an executing result; a process
# with a route can. The claim follows the interface, not the preference.
import pathlib
import unittest

from tethys_search.fetch_policy import FetchError
from tethys_evidence import visual_path as vp

class ShapeTests(unittest.TestCase):
    def test_only_loopback_is_no_route(self):
        self.assertFalse(vp.has_route(["lo"]))
        self.assertFalse(vp.has_route([]))

    def test_a_named_interface_is_a_route(self):
        self.assertTrue(vp.has_route(["lo", "ens18"]))
        self.assertTrue(vp.has_route(["lo", "ts4-private"]))

    def test_a_process_with_no_route_claims_no_executing_result(self):
        self.assertIsNone(vp.rows_for_provider("google_lens", "https://example.org/a.jpg",
                                              interfaces=["lo"]))

    def test_an_unbound_process_is_not_claimed_as_the_executing_path(self):
        # open_path records which client made the document; a browser whose own route is unknown
        # is refused rather than assumed.
        class Browser:
            def new_context(self, **kwargs):
                return type("C", (), {"request": type("S", (), {"get": lambda self, u, **k: None})(),
                                      "new_page": lambda self: None, "close": lambda self: None})()
        with self.assertRaises(FetchError):
            vp.open_path(Browser(), "standard")

    def test_a_local_path_is_not_a_provider_address(self):
        for bad in ("/tmp/x.jpg", "http://example.org/x.jpg", "", None):
            with self.assertRaises(FetchError):
                vp.public_image(bad)

    def test_the_providers_are_named_by_the_shape_that_answered_them(self):
        self.assertEqual(vp.image_url("google_lens", "https://example.org/a.jpg"),
                         "https://lens.google.com/v3/upload?url=https%3A%2F%2Fexample.org%2Fa.jpg")
        self.assertEqual(vp.image_url("bing_visual", "https://example.org/a.jpg"),
                         "https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=https%3A%2F%2Fexample.org%2Fa.jpg")

if __name__ == "__main__":
    unittest.main()

class VisualUnitTests(unittest.TestCase):
    """The unit a visual request runs through. No unit is started; what is asserted is that the
    shape, the guard and the cache belong to the same decision. A visual upload is the only case
    where the browser must make its own document, so only that case changes."""
    def test_a_visual_request_changes_only_the_visual_shape(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
        import c005 as c
        self.assertTrue(c.visual_job_shape({"request": {"operation": "visual_upload",
                                                        "provider": "google_lens"}}))
        self.assertFalse(c.visual_job_shape({"request": {"operation": "fetch_public_image"}}))
        # A plain-path provider does not change the shape, even on a visual request.
        self.assertFalse(c.visual_job_shape({"request": {"operation": "visual_upload",
                                                        "provider": "iqdb"}}))
        self.assertFalse(c.visual_job_shape({"request": {"operation": "visual_upload"}}))

    def test_a_visual_upload_needs_a_cache_the_account_owns(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
        import c005 as c
        from tethys_search import fetch_browser as fb
        row = {"request": {"operation": "visual_upload", "provider": "google_lens"}}
        self.assertTrue(c.visual_job_shape(row))
        paths = fb.job_runtime_paths("standard", "/var/lib/tethys-search-c005-cache")
        self.assertEqual(paths["XDG_CACHE_HOME"], "/var/lib/tethys-search-c005-cache")
        with self.assertRaises(Exception):
            fb.job_runtime_paths("standard", "/root/.cache")

if __name__ == "__main__":
    unittest.main()

class RequestShapeTests(unittest.TestCase):
    """Both forms are read, because which form a worker receives depends on the unit that starts
    it. Nothing is assumed about the caller."""
    def setUp(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
        self.c = __import__("c005")

    def test_the_row_form_and_the_request_form_agree(self):
        request = {"operation": "visual_upload", "provider": "google_lens"}
        self.assertTrue(self.c.visual_job_shape({"request": request}))
        self.assertTrue(self.c.visual_job_shape(request))

    def test_a_plain_path_provider_changes_neither_form(self):
        for form in ({"request": {"operation": "visual_upload", "provider": "iqdb"}},
                     {"operation": "visual_upload", "provider": "iqdb"}):
            self.assertFalse(self.c.visual_job_shape(form))

    def test_no_cache_path_is_refused_for_an_unbound_account(self):
        from tethys_search import fetch_browser as fb
        with self.assertRaises(Exception):
            fb.job_runtime_paths("standard", "/root/.cache")

if __name__ == "__main__":
    unittest.main()

class ImportShapeTests(unittest.TestCase):
    """The operator is loaded with -I, which ignores PYTHONPATH. A top-level import in the
    operator module therefore fails before any path is inserted, and the deploy stops. What is
    tested is that the operator module does not import the source tree at top level."""
    def test_the_operator_module_imports_the_source_tree_only_after_the_paths_are_set(self):
        path = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "c006_c007.py"
        lines = path.read_text().splitlines()
        top_level = [l for l in lines if l.startswith(("import tethys", "from tethys"))]
        self.assertEqual(top_level, [])
        # The decision function is reached through the module that inserted the path.
        body = "\n".join(lines)
        self.assertIn("from tethys_search import fetch_browser as fb", body)
        self.assertIn("def preflight", body)
        self.assertIn("c.add_guard_for(row", body)

if __name__ == "__main__":
    unittest.main()
