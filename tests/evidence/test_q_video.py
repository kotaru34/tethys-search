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

    def test_video_fallback_separate_unverified_and_scoped(self):
        import json
        from tethys_quality.api import execute
        from unittest.mock import Mock
        clip={"url":"https://youtube.com/watch?v=other","title":"Unrelated","engine":"youtube"}
        page={"url":"https://www.reddit.com/r/cats/comments/abc","title":"Cat knocking over glass","engine":"seznam"}
        other={"url":"https://reddit.com.evil.example/cats","title":"Cat knocking over glass","engine":"seznam"}
        def response(rows):
            return 200,"application/json",json.dumps({"results":rows,"unresponsive_engines":[]}).encode()
        request=Mock(side_effect=[response([clip]),response([page,other])])
        r=execute(request,{"operation":"search","category":"video","query":"site:reddit.com cat knocking over glass","profile":"standard"})
        self.assertEqual(r["status"],"partial")
        self.assertEqual(r["results"],[])
        self.assertEqual(len(r["video_page_references"]),1)
        self.assertEqual(r["video_page_references"][0]["result_kind"],"video_page_reference")
        self.assertEqual(request.call_count,2)
        self.assertEqual(request.call_args_list[1].args[1]['engines'],'duckduckgo,seznam')
    def test_video_healthy_no_fallback(self):
        import json
        from tethys_quality.api import execute
        from unittest.mock import Mock
        rows=[{"url":"https://youtube.com/watch?v="+str(i),"title":"BGP tutorial","engine":"youtube"} for i in range(3)]
        req=Mock(return_value=(200,"application/json",json.dumps({"results":rows,"unresponsive_engines":[]}).encode()))
        r=execute(req,{"operation":"search","category":"video","query":"BGP tutorial"})
        self.assertEqual(r["status"],"ok")
        req.assert_called_once()

    def test_select_only_evidenced_non_youtube_provider(self):
        from tethys_quality.video import recommend_pool
        from tethys_quality.policy import installed_video_pool
        p={"comparison_pool":["qwant videos","vimeo"],"providers":{"qwant videos":{"status":"ok"},"vimeo":{"status":"ok"}},
           "composites":{"community":{"native_top5":[{"host":"reddit.com","title":"Cat knocking over glass video","engines":["qwant videos"]},
                         {"host":"youtube.com","title":"Cat knocking over glass video","engines":["vimeo"]}],"blocked_engines":[]}}}
        self.assertEqual(recommend_pool(p),["qwant videos"])
        cfg=production_settings(recommend_pool(p))
        self.assertEqual(installed_video_pool(cfg),("youtube","qwant videos"))
        cfg["server"]["image_proxy"]=True
        with self.assertRaises(ValueError):
            installed_video_pool(cfg)
    def test_blocked_provider_not_selected(self):
        from tethys_quality.video import recommend_pool
        p={"comparison_pool":["qwant videos"],"providers":{"qwant videos":{"status":"ok"}},
           "composites":{"community":{"native_top5":[{"host":"reddit.com","title":"Cat knocking over glass video","engines":["qwant videos"]}],"blocked_engines":["qwant videos"]}}}
        self.assertEqual(recommend_pool(p),[])
