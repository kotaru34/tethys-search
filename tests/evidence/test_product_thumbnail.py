import base64
import hashlib
import hmac
import io
import unittest
from urllib.parse import urlencode
from unittest.mock import Mock
from PIL import Image,PngImagePlugin
from tethys_evidence.thumbnail import signed_thumbnail_url,render_signed_thumbnail,MAX_JPEG,MAX_EDGE,MAX_SOURCE
from tethys_evidence.worker import handle

SECRET="synthetic-ci-only"
URL="https://example.org/image.png"

def query(url=URL):
    return urlencode({"url":url,"h":hmac.new(SECRET.encode(),url.encode(),hashlib.sha256).hexdigest()})

class ThumbnailTests(unittest.TestCase):
    def test_native_signature_and_exact_parameters(self):
        self.assertEqual(signed_thumbnail_url(query(),SECRET),URL)
        for value in (query()+"&h="+"0"*64,query()+"&x=1",query().replace("image.png","other.png"),"url=%ZZ&h="+"0"*64):
            with self.subTest(value=value[:60]),self.assertRaises(ValueError):
                signed_thumbnail_url(value,SECRET)

    def test_signed_unsafe_or_unsupported_urls_are_still_denied(self):
        fetch=Mock()
        normalize=Mock()
        for url in ("http://example.org/a.png","https://127.0.0.1/a.png","https://example.org/a.png?token=x","https://example.org/a.png#part","https://user:pass@example.org/a.png"):
            result=render_signed_thumbnail(query(url),SECRET,fetch,normalize)
            self.assertEqual(result["status"],"blocked")
        fetch.assert_not_called()
        normalize.assert_not_called()

    def test_real_offline_raster_strips_metadata_and_bounds_output(self):
        raw=io.BytesIO()
        info=PngImagePlugin.PngInfo()
        info.add_text("comment","synthetic metadata")
        Image.new("RGBA",(1200,600),(255,100,50,128)).save(raw,format="PNG",pnginfo=info)
        network=Mock(return_value={"status":"ok","mime":"image/png","data_b64":base64.b64encode(raw.getvalue()).decode()})
        result=render_signed_thumbnail(query(),SECRET,network,handle)
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["mime"],"image/jpeg")
        self.assertLessEqual(result["bytes"],MAX_JPEG)
        self.assertNotIn(b"synthetic metadata",result["data"])
        with Image.open(io.BytesIO(result["data"])) as im:
            self.assertEqual(im.size,(MAX_EDGE,MAX_EDGE//2))
            self.assertEqual(im.mode,"RGB")
            self.assertFalse(im.getexif())
        network.assert_called_once_with({"operation":"fetch_public_image","url":URL})

    def test_failed_acquisition_does_not_decode_or_retry(self):
        network=Mock(return_value={"status":"unavailable","error":"image_http_status","http_status":302})
        offline=Mock()
        result=render_signed_thumbnail(query(),SECRET,network,offline)
        self.assertEqual(result,{"status":"unavailable","error":"thumbnail_acquisition","acquisition_reason":"image_http_status","http_status":302})
        network.assert_called_once()
        offline.assert_not_called()

    def test_oversize_or_nonraster_never_reaches_normalizer(self):
        for row in ({"status":"ok","mime":"image/svg+xml","data_b64":"PHN2Zz4="},
                    {"status":"ok","mime":"image/png","data_b64":base64.b64encode(bytes(MAX_SOURCE+1)).decode()}):
            offline=Mock()
            result=render_signed_thumbnail(query(),SECRET,Mock(return_value=row),offline)
            self.assertEqual(result["status"],"unavailable")
            offline.assert_not_called()

    def test_invalid_raster_is_not_returned_as_browser_content(self):
        network=Mock(return_value={"status":"ok","mime":"image/png","data_b64":base64.b64encode(b"not an image").decode()})
        # Production offline worker maps invalid raster to a rejected reply.
        offline=Mock(return_value={"status":"rejected","error":"invalid_image"})
        self.assertEqual(render_signed_thumbnail(query(),SECRET,network,offline)["error"],"thumbnail_normalization")
