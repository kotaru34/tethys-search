import unittest
from tethys_quality.policy import POOLS,EXPERIMENTS,trial_settings,production_settings
from tethys_quality.video import metadata,youtube
from tethys_quality.measure import normalize
from tethys_quality.rank import compact_rows

class VideoTests(unittest.TestCase):
    def test_promoted_and_optional(self):
        self.assertIn("google cse",POOLS["standard"])
        self.assertIn("google cse images",POOLS["image"])
        self.assertEqual(POOLS["video"],("youtube",))
        self.assertIn("google videos",EXPERIMENTS)
        self.assertIn("sepiasearch",EXPERIMENTS)
        self.assertIn("bing videos",EXPERIMENTS)
        c=production_settings()
        self.assertNotIn("secret_key",c["server"])
        self.assertNotIn("bind_address",c["server"])
        self.assertFalse(c["server"]["image_proxy"])
        self.assertEqual(c["general"]["instance_name"],"Tethys Search")
    def test_video_metadata_not_playback(self):
        p={"results":[{"url":"https://vimeo.com/123","title":"BGP tutorial","engine":"vimeo","length":"5:00","author":"A","iframe_src":"https://example.org/track","thumbnail":"https://example.org/track.jpg"}],"unresponsive_engines":[]}
        rows,_=normalize(p,{"vimeo"},"video")
        r=compact_rows(rows,"BGP",category="video")[0]
        self.assertEqual(r["result_kind"],"indexed_video")
        self.assertFalse(r["playback_verified"])
        self.assertEqual(r["length"],"5:00")
        self.assertNotIn("iframe_src",r)
        self.assertNotIn("thumbnail",r)
    def test_domain_boundary(self):
        self.assertTrue(youtube("https://www.youtube.com/watch?v=x"))
        self.assertTrue(youtube("https://youtu.be/x"))
        self.assertFalse(youtube("https://youtube.com.example.org/video"))
