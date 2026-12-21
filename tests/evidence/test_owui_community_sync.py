"""Registry pin rotation and same-config Docker replacement fixtures."""
import copy
import hashlib
import os
import socket
import tempfile
from pathlib import Path
import sys
import unittest
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from sync_owui_community_hash import (KEY, ID_KEY, Failure, FUNCTIONS, sync, payload,
                                      preflight, verify_clone, docker, inspect, create)
from build_owui_simple_tool import build

class FakeHost:
    def __init__(self,source):
        self.source=source
        self.digest=hashlib.sha256(source.encode()).hexdigest()
        self.old={
            "Id":"old","Name":"/open-webui","Image":"sha256:"+"a"*64,
            "Config":{"Image":"old-tag","Env":[KEY+"="+"0"*64,ID_KEY+"=tethys_search","KEEP=value"],
                      "Labels":{},"Hostname":"fixed"},
            "HostConfig":{"NetworkMode":"bridge","RestartPolicy":{"Name":"unless-stopped"},
                          "PortBindings":{"8080/tcp":[{"HostIp":"","HostPort":"3000"}]}},
            "Mounts":[{"Type":"volume","Name":"test-data","Destination":"/app/backend/data","RW":True}],
            "NetworkSettings":{"Networks":{"bridge":{}}},
            "State":{"Running":True},
        }
        self.containers={"old":self.old}
        self.calls=[]
        self.grants=[{"principal_type":"group","permission":"read","principal_id":"fixture-group"}]
        self.fail_health=False
        self.change_mount=False
    def inspect(self,name):
        return copy.deepcopy(next(i for i in self.containers.values() if name in (i["Id"],i["Name"].lstrip("/"))))
    def probe(self,name):
        i=self.inspect(name)
        pin=next(x.split("=",1)[1] for x in i["Config"]["Env"] if x.startswith(KEY+"="))
        return {"id":"tethys_search","configured_id":"tethys_search","configured_hash":pin,
                "source":self.source,"owner":"owner","active":True,"grants":copy.deepcopy(self.grants),
                "specs":[{"name":n} for n in FUNCTIONS],"policy_accepts":pin==self.digest}
    def create(self,name,body):
        self.calls.append(("create",name))
        i=copy.deepcopy(self.old)
        i["Id"]="new";i["Name"]="/"+name;i["State"]["Running"]=False
        i["Config"]={k:v for k,v in body.items() if k!="HostConfig"}
        i["HostConfig"]=body["HostConfig"]
        if self.change_mount:
            i["Mounts"][0]["Name"]="wrong-volume"
        self.containers["new"]=i
        return "new"
    def docker(self,*args):
        self.calls.append(args)
        if args[0]=="stop":self.containers[args[-1]]["State"]["Running"]=False
        elif args[0]=="rename":self.containers[args[1]]["Name"]="/"+args[2]
        elif args[0]=="start":self.containers[args[1]]["State"]["Running"]=True
        elif args[0]=="rm":del self.containers[args[1]]
    def ready(self,*args):
        if self.fail_health:raise Failure("replacement_health_timeout")
    def run(self,expected):
        return sync(expected,inspect_fn=self.inspect,probe_fn=self.probe,create_fn=self.create,
                    docker_fn=self.docker,ready_fn=self.ready,stamp="fixture")

class CommunitySyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source,_=build()
    def test_rotate_only_pin_same_configuration_and_idempotence(self):
        host=FakeHost(self.source+"\n")
        receipt=host.run(self.source)
        self.assertEqual(receipt["status"],"community_native_pin_synced")
        self.assertEqual(receipt["source_sha256"],host.digest)
        self.assertTrue(receipt["community_policy_accepts"])
        self.assertFalse(host.containers["old"]["State"]["Running"])
        self.assertTrue(host.containers["new"]["State"]["Running"])
        self.assertEqual(host.containers["old"]["Name"],"/open-webui-prepin-fixture")
        self.assertIn("KEEP=value",host.containers["new"]["Config"]["Env"])
        calls=len(host.calls)
        self.assertEqual(host.run(self.source)["status"],"community_pin_already_current")
        self.assertEqual(len(host.calls),calls)
    def test_unreviewed_source_never_rotates(self):
        host=FakeHost(self.source+"\nprint('unreviewed')\n")
        with self.assertRaisesRegex(Failure,"installed_source_not_reviewed"):
            host.run(self.source)
        self.assertFalse(host.calls)
    def test_mount_change_never_stops_production(self):
        host=FakeHost(self.source);host.change_mount=True
        with self.assertRaisesRegex(Failure,"mounts_changed"):
            host.run(self.source)
        self.assertTrue(host.containers["old"]["State"]["Running"])
        self.assertEqual(set(host.containers),{"old"})
        self.assertFalse(any(c[0]=="stop" for c in host.calls))
    def test_failed_health_rolls_back_original_container(self):
        host=FakeHost(self.source);host.fail_health=True
        with self.assertRaisesRegex(Failure,"replacement_health_timeout"):
            host.run(self.source)
        self.assertEqual(set(host.containers),{"old"})
        self.assertEqual(host.containers["old"]["Name"],"/open-webui")
        self.assertTrue(host.containers["old"]["State"]["Running"])
    def test_docker_oom_default_equivalent_but_true_not_ignored(self):
        host=FakeHost(self.source)
        host.old["HostConfig"]["OomKillDisable"]=None
        new=copy.deepcopy(host.old)
        new["Config"]["Env"]=[KEY+"="+host.digest if v.startswith(KEY+"=") else v for v in new["Config"]["Env"]]
        new["HostConfig"]["OomKillDisable"]=False
        verify_clone(host.old,new,host.digest)
        new["HostConfig"]["OomKillDisable"]=True
        with self.assertRaisesRegex(Failure,"host_config_changed"):
            verify_clone(host.old,new,host.digest)
    def test_unmanaged_or_unsafe_configuration_refused(self):
        host=FakeHost(self.source)
        host.old["Config"]["Labels"]={"com.docker.compose.project":"fixture"}
        with self.assertRaisesRegex(Failure,"compose_managed_container"):host.run(self.source)
        self.assertFalse(host.calls)

@unittest.skipUnless(os.environ.get("TETHYS_DOCKER_FIXTURE")=="1","requires CI Docker daemon")
class RealDockerCloneTests(unittest.TestCase):
    def test_create_inspect_start_config_and_mount_equivalence(self):
        # A harmless fixture; never access a production container or database.
        token=uuid.uuid4().hex[:12]
        name="tethys-pin-fixture-"+token
        volume=name+"-data"
        clone=name+"-clone"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        temp=tempfile.TemporaryDirectory()
        try:
            docker("volume","create",volume)
            docker("run","-d","--name",name,"--restart","unless-stopped","--network","bridge",
                   "--add-host","host.docker.internal:host-gateway","-e",ID_KEY+"=tethys_search",
                   "-e",KEY+"="+"0"*64,"-e","KEEP=fixture","-v",volume+":/app/backend/data",
                   "-v",temp.name+":/fixture-bind:ro","-p",f"127.0.0.1:{port}:8080",
                   "alpine:3.20","sleep","300")
            old=inspect(name)
            preflight(old)
            digest="1"*64
            cid=create(clone,payload(old,digest))
            replacement=inspect(cid)
            for k in sorted(set(old["HostConfig"])|set(replacement["HostConfig"])):
                if old["HostConfig"].get(k)!=replacement["HostConfig"].get(k):
                    print("fixture host config delta",k,repr(old["HostConfig"].get(k)),repr(replacement["HostConfig"].get(k)),flush=True)
            verify_clone(old,replacement,digest)
            docker("stop",name)
            docker("start",cid)
            verify_clone(old,inspect(cid),digest)
        finally:
            for n in (clone,name):
                try:docker("rm","-f",n)
                except Failure:pass
            try:docker("volume","rm",volume)
            except Failure:pass
            temp.cleanup()
