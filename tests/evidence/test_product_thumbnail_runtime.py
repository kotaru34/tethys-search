import base64
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch,Mock
from PIL import Image
from tethys_evidence.gateway_backend import validate_backend
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.worker import handle
from tethys_evidence.thumbnail import MAX_JPEG
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007 as op

ROW={"operation":"thumbnail_live","profile":"standard","url":"https://example.org/fixture.png"}

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        image=io.BytesIO()
        Image.new("RGB",(400,200),"purple").save(image,format="PNG")
        self.fetched={"status":"ok","mime":"image/png","data_b64":base64.b64encode(image.getvalue()).decode(),"cache_ttl_seconds":20}
    def test_internal_broker_schema_does_not_expose_model_operation(self):
        self.assertEqual(validate_backend(ROW),ROW)
        for row in (ROW|{"profile":"private"},ROW|{"url":"https://127.0.0.1/x.png"},ROW|{"url":"https://example.org/a?token=x"},ROW|{"extra":"x"}):
            with self.assertRaises((ValueError,TypeError)):
                validate_backend(row)
        backend=Mock()
        gateway=LocalGateway(backend)
        result=gateway.handle("model",{"action":"execute","user":"u","chat":"c","request":ROW})
        self.assertNotEqual(result["status"],"ok")
        backend.assert_not_called()
    def test_combined_operator_acquisition_and_raster_hold_same_lock(self):
        entered=[]
        @contextlib.contextmanager
        def lock():
            entered.append(True)
            try:
                yield
            finally:
                entered.pop()
        class C:
            pass
        c=C()
        c.lock=lock
        c.base=Mock()
        def network(row):
            self.assertEqual(entered,[True])
            self.assertEqual(row,{"operation":"fetch_public_image","url":ROW["url"]})
            return self.fetched
        def offline(row):
            self.assertEqual(entered,[True])
            self.assertEqual(row["operation"],"thumbnail_raster")
            return handle(row)
        with patch.object(op,"c",c),patch.object(op,"preflight"),patch.object(op,"network",side_effect=network) as fetch,patch.object(op,"offline",side_effect=offline) as decode:
            result=op.run_locked(ROW)
        self.assertEqual(result["status"],"ok")
        data=base64.b64decode(result["data_b64"],validate=True)
        self.assertLessEqual(len(data),MAX_JPEG)
        self.assertEqual(result["bytes"],len(data))
        self.assertEqual(result["cache_ttl_seconds"],20)
        self.assertEqual(entered,[])
        fetch.assert_called_once()
        decode.assert_called_once()
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.size,(320,160))
    def test_worker_failure_is_not_swallowed_as_normal_refusal(self):
        with patch.object(op,"network",side_effect=RuntimeError("worker_runtime_failed")),patch.object(op,"offline") as offline:
            with self.assertRaisesRegex(RuntimeError,"worker_runtime_failed"):
                op.thumbnail_live(ROW)
            offline.assert_not_called()
        with patch.object(op,"network",return_value=self.fetched),patch.object(op,"offline",side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                op.thumbnail_live(ROW)
    def test_failed_or_unsafe_acquisition_never_decodes(self):
        with patch.object(op,"network",return_value={"status":"unavailable","error":"image_http_status"}) as fetch,patch.object(op,"offline") as offline:
            self.assertEqual(op.thumbnail_live(ROW)["error"],"thumbnail_acquisition")
            self.assertEqual(op.thumbnail_live(ROW|{"url":"https://127.0.0.1/x"})["status"],"blocked")
            fetch.assert_called_once()
            offline.assert_not_called()
