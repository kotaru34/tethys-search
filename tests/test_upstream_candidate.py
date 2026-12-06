from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import upstream_candidate as u

class UpstreamCandidateTests(unittest.TestCase):
    def metadata(self):
        return [{"Os":"linux","Architecture":"amd64","Id":"sha256:"+"a"*64,
                 "RepoDigests":[u.IMAGE_REPO+"@sha256:"+"b"*64],
                 "Config":{"Labels":{"org.opencontainers.image.revision":u.SOURCE_REV}}}]

    def test_exact_image(self):
        self.assertEqual(u.image_identity(self.metadata())["image"],u.IMAGE_REPO+"@sha256:"+"b"*64)

    def test_wrong_revision(self):
        data=self.metadata()
        data[0]["Config"]["Labels"]["org.opencontainers.image.revision"]="wrong"
        with self.assertRaises(u.base.GateError):
            u.image_identity(data)

    def test_wrong_registry(self):
        data=self.metadata()
        data[0]["RepoDigests"]=["example.com/image@sha256:"+"b"*64]
        with self.assertRaises(u.base.GateError):
            u.image_identity(data)

    def test_loopback_only(self):
        data={"NetworkSettings":{"Ports":{"8080/tcp":[{"HostIp":"127.0.0.1","HostPort":"32800"}]}}}
        self.assertEqual(u.canary_port(data),32800)
        data["NetworkSettings"]["Ports"]["8080/tcp"][0]["HostIp"]="0.0.0.0"
        with self.assertRaises(u.base.GateError):
            u.canary_port(data)

    def test_no_fallback_or_challenge_accepted(self):
        good={"title":"FreeBSD","url":"https://freebsd.org/","engine":"duckduckgo"}
        for results,errors,expected in [([good],[],"ok"),
            ([good,dict(good,engine="bing")],[],"failed"),
            ([good],[["duckduckgo","CAPTCHA"]],"failed"),
            ([],[],"failed")]:
            with self.subTest(expected=expected), patch.object(u.quality,"get_json",return_value={
                "results":results,"unresponsive_engines":errors}) as request:
                self.assertEqual(u.web_probe("duckduckgo","FreeBSD")["status"],expected)
                request.assert_called_once_with("/search",{"q":"FreeBSD","format":"json",
                    "language":"en","engines":"duckduckgo"})

if __name__=="__main__":
    unittest.main()
