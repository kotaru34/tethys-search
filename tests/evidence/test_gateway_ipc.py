import base64
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import Mock,patch
from tethys_evidence.gateway_wire import HEADER,WireError,receive,send,serve_connection,peer_uid
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.gateway_backend import validate_backend,OperatorBackend

class WireTests(unittest.TestCase):
    def test_frames(self):
        a,b=socket.socketpair()
        with a,b:
            self.assertEqual(peer_uid(a),os.getuid())
            send(a,{"x":"hello"},100,1)
            self.assertEqual(receive(b,100,1),{"x":"hello"})
            for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'[]'):
                a.sendall(HEADER.pack(len(raw))+raw)
                with self.assertRaises(WireError):
                    receive(b,100,1)
            a.sendall(HEADER.pack(101))
            with self.assertRaisesRegex(WireError,"frame_budget"):
                receive(b,100,1)
    def test_peer_denied_before_read(self):
        a,b=socket.socketpair()
        handler=Mock()
        with a,b:
            serve_connection(a,{},handler)
            self.assertEqual(receive(b,1024,1)["error"],"peer_denied")
        handler.assert_not_called()
    def test_short_frame(self):
        a,b=socket.socketpair()
        with a,b:
            a.sendall(HEADER.pack(12)+b'{}')
            a.shutdown(socket.SHUT_WR)
            with self.assertRaisesRegex(WireError,"truncated_frame"):
                receive(b,100,1)

class LocalTests(unittest.TestCase):
    def setUp(self):
        self.backend=Mock(return_value={"status":"ok","matches":[]})
        self.g=LocalGateway(self.backend)
    def call(self,role,action,request,chat="chat"):
        return self.g.handle(role,{"action":action,"user":"user","chat":chat,"request":request})
    def test_role_split_and_consent(self):
        add={"profile":"standard","mime":"image/jpeg","data_b64":"YWJj"}
        self.assertEqual(self.call("model","attachment_add",add)["status"],"blocked")
        a=self.call("consent","attachment_add",add)["attachment_id"]
        grant={"profile":"standard","attachment_id":a,"mode":"product","providers":["yandex_cbir"]}
        self.assertEqual(self.call("model","attachment_grant",grant)["status"],"blocked")
        c=self.call("consent","attachment_grant",grant)["consent_id"]
        row=grant|{"operation":"reverse_image","consent_id":c}
        self.assertEqual(self.call("consent","execute",row)["status"],"blocked")
        self.assertEqual(self.call("model","execute",row,chat="other")["status"],"invalid_request")
        self.assertEqual(self.call("model","execute",row)["status"],"ok")
        self.assertEqual(self.call("model","execute",row)["status"],"invalid_request")
        self.backend.assert_called_once()
    def test_profile_and_wrong_fields(self):
        self.assertEqual(self.call("consent","attachment_add",{"profile":"private"})["status"],"blocked")
        self.assertEqual(self.call("model","execute",{"profile":"standard","operation":"search","query":"x","user":"forged"})["status"],"invalid_request")
        self.backend.assert_not_called()

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.search={"operation":"search_live","profile":"standard","category":"standard","query":"FreeBSD","max_results":10}
        self.visual={"operation":"visual_search","profile":"standard","providers":["yandex_cbir"],"consent":True,"mode":"product","data_b64":"YWJj","crop":None,"hint":"","max_results":10}
    def test_strict_operations(self):
        self.assertEqual(validate_backend(self.search),self.search)
        self.assertEqual(validate_backend(self.visual),self.visual)
        for row in ({"operation":"shell","command":"id"},self.search|{"query":"!google x"},
                    self.search|{"profile":"private"},self.search|{"engines":"google"},
                    self.visual|{"providers":["bing_visual"]},self.visual|{"fixture":"nalgene_public"},
                    self.visual|{"data_b64":"bad!"},self.visual|{"consent":False}):
            with self.assertRaises(ValueError):
                validate_backend(row)
    def test_marker_blocks_restart_and_clears_only_on_completion(self):
        with tempfile.TemporaryDirectory() as d:
            fault=Path(d)/"fault"
            b=OperatorBackend("a"*40,fault=fault)
            with patch.object(b,"check_revision"),patch("tethys_evidence.gateway_backend.sp.Popen") as popen:
                process=popen.return_value
                process.returncode=0
                def complete(*a,**kw):
                    self.assertTrue(fault.exists())
                    return b'{"status":"ok"}',None
                process.communicate.side_effect=complete
                self.assertEqual(b(self.search)["status"],"ok")
                self.assertFalse(fault.exists())
                process.communicate.side_effect=None
                process.communicate.return_value=(b'{"status":"unavailable","error":"operator_failed"}',None)
                self.assertEqual(b(self.search)["error"],"operator_review_required")
                self.assertTrue(fault.exists())
                restarted=OperatorBackend("a"*40,fault=fault)
                self.assertEqual(restarted(self.search)["error"],"operator_review_required")
                self.assertEqual(popen.call_count,2)
