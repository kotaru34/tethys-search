import unittest
from tethys_quality.profile_fetch_acceptance import observe,TOR_HOME,DEBIAN_ABOUT

class ProfileFetchAcceptanceTests(unittest.TestCase):
    def result(self,**kw):
        return {"status":"ok","profile":"tor","url":DEBIAN_ABOUT,"http_status":200,
                "markdown":"Debian is an operating system. "*10,"method":"dom_markdown"}|kw
    def test_real_content_and_public_identity(self):
        r=observe(self.result(),"tor",DEBIAN_ABOUT,("debian","operating system"))
        self.assertTrue(r["http_observed"])
        self.assertTrue(r["content_observed"])
        self.assertNotIn("markdown",r)
    def test_http_success_not_content_success(self):
        r=observe(self.result(status="insufficient",markdown="",error="no_extracted_text"),"tor",DEBIAN_ABOUT)
        self.assertTrue(r["http_observed"])
        self.assertFalse(r["content_observed"])
    def test_wrong_origin_profile_or_marker(self):
        for result in (self.result(url=TOR_HOME),self.result(profile="private"),
                       self.result(url="https://www.debian.org/intro/about.en.html"),
                       self.result(markdown="Other page "*50),
                       self.result(warnings=["access_interstitial"])):
            self.assertFalse(observe(result,"tor",DEBIAN_ABOUT,("debian","operating system"))["content_observed"])
    def test_successful_auto_render_is_content(self):
        self.assertTrue(observe(self.result(method="chromium+dom_markdown"),"tor",DEBIAN_ABOUT,("debian",))["content_observed"])
