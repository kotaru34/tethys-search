#!/usr/bin/env python3
"""Real network namespace/nft test using only a synthetic isolated uplink."""
import json
import os
from pathlib import Path
import signal
import shutil
import tarfile
import subprocess as sp
import sys
import tempfile
import time

import c004_config as cfg
import c004_runtime as rt

UP="ts4-fixture-up"
IMAGE="tethys-c004-fixture:local"
V=cfg.validate({"nic":"fixturewan","address":"192.0.2.2/30","gateway":"192.0.2.1",
    "dns":"9.9.9.9","expected_exit":"93.184.216.34","blocked_public":[],
    "router_fail_closed_confirmed":True})
SERVER=r"""
import socket,struct,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"fixture")
def dns():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    s.bind(("9.9.9.9",53))
    while True:
        q,a=s.recvfrom(1024)
        i=12
        while i<len(q) and q[i]: i+=q[i]+1
        question=q[12:i+5]
        if len(question)<5: continue
        qt=struct.unpack("!H",question[-4:-2])[0]
        if qt!=1:
            s.sendto(q[:2]+struct.pack("!5H",0x8180,1,0,0,0)+question,a)
            continue
        s.sendto(q[:2]+struct.pack("!5H",0x8180,1,1,0,0)+question+b"\xc0\x0c"+struct.pack("!HHIH",1,1,10,4)+socket.inet_aton("93.184.216.34"),a)
threading.Thread(target=dns,daemon=True).start()
ThreadingHTTPServer(("0.0.0.0",80),Handler).serve_forever()
"""

def require(ok,msg):
    if not ok:
        raise AssertionError(msg)

def spawn(ns,*args):
    prefix=["ip","netns","exec",ns] if ns else []
    return sp.Popen(prefix+list(args),stdout=sp.DEVNULL,stderr=sp.DEVNULL)

def http(ns,addr,port):
    return spawn(ns,sys.executable,"-m","http.server",str(port),"--bind",addr)

def local(url,user=None):
    prefix=["runuser","-u",user,"--"] if user else []
    return rt.call(*prefix,"curl","-q","--silent","--fail","--noproxy","*","--proxy","",
                   "--max-time","3",url,check=False).returncode

def build_worker_fixture(directory):
    # Local static executable only; no external container registry needed by CI.
    root=Path(directory)/"rootfs"
    (root/"bin").mkdir(parents=True)
    busybox=Path(shutil.which("busybox")).resolve()
    shutil.copyfile(busybox,root/"bin/busybox")
    (root/"bin/busybox").chmod(0o755)
    for name in ("sh","sleep","cat","httpd","wget"):
        (root/"bin"/name).symlink_to("busybox")
    archive=Path(directory)/"rootfs.tar"
    with tarfile.open(archive,"w") as tar:
        tar.add(root/"bin",arcname="bin")
    rt.call("docker","import",str(archive),IMAGE,timeout=60)
    rt.STATE=Path(directory)/"state"
    rt.RUN=Path(directory)/"run"
    rt.OWNER=rt.STATE/"runtime-owned.json"
    rt.STATE.mkdir()
    rt.RUN.mkdir()
    rt.RUN.chmod(0o755)
    for role in cfg.HOST:
        p=rt.STATE/role
        (p/"settings").mkdir(parents=True)
        (p/"settings").chmod(0o755)
        rt.settings_file(p/"settings/index.html","fixture",0o644)
        rt.settings_file(p/"secret.env","FIXTURE=1\n")

def fixture_nft(ns,body):
    prefix=("ip","netns","exec",ns) if ns else ()
    for args in (("-c","-f","-"),("-f","-")):
        p=rt.call(*prefix,"nft",*args,data=body.encode(),check=False)
        if p.returncode:
            raise AssertionError("synthetic nft diagnostic: "+p.stderr.decode(errors="replace"))

def main():
    rt.nft=fixture_nft
    require(os.geteuid()==0,"isolated root CI runner required")
    require(UP not in rt.namespaces(),"fixture collision")
    processes=[]
    prepared=False
    cap=None
    with tempfile.TemporaryDirectory(prefix="c004-fixture-") as directory:
        try:
            rt.ip("netns","add",UP)
            rt.ip("link","add","fixturewan","type","veth","peer","name","fixturepeer")
            rt.ip("link","set","fixturepeer","netns",UP)
            rt.nip(UP,"addr","add","192.0.2.1/30","dev","fixturepeer")
            rt.link_up(UP,"fixturepeer")
            rt.link_up(UP,"lo")
            for addr in ("93.184.216.34","9.9.9.9"):
                rt.nip(UP,"addr","add",addr+"/32","dev","lo")
            rt.clean_start(V)
            prepared=True
            build_worker_fixture(directory)
            rt.settings_file(rt.STATE/"runtime.json",json.dumps({"config":V})+"\n")
            rt.mark_owned(V)
            for role in cfg.HOST:
                rt.setup_worker(role,IMAGE,["/bin/httpd","-f","-p","8080","-h","/etc/searxng"],V)
            rt.ip("netns","add",cfg.NS["uplink"])
            rt.setup_probe_dns(V)
            rt.wire(V,"fixturebr0")
            require(rt.nex(cfg.NS["uplink"],"arping","-D","-q","-I",V["nic"],"-c","1","-w","2",V["gateway"],check=False).returncode!=0,"duplicate IPv4 not detected")
            for role in cfg.HOST:
                links=json.loads(rt.out("ip","-n",cfg.NS[role],"-j","link","show"))
                require(all(x["mtu"]==V["mtu"] for x in links if x["ifname"]!="lo"),"worker MTU mismatch")
            routes=json.loads(rt.out("ip","-n",cfg.NS["uplink"],"-j","-4","route","show","default"))
            require(len(routes)==1 and rt.route_mtu(routes[0])==V["mtu"],"uplink route MTU mismatch")
            for role in cfg.HOST:
                rt.settings_file(rt.RUN/role/"ready","ready\n",0o444)
                require(rt.out("docker","inspect","--format","{{.HostConfig.NetworkMode}}",rt.NAMES[role])=="none","Docker network mode")
            processes.append(http(None,cfg.HOST["private"][1],8080))
            processes.append(http(cfg.NS["uplink"],cfg.TRANSIT["tor"][1],9050))
            processes.append(spawn(UP,sys.executable,"-c",SERVER))
            pcap=str(Path(directory)/"fixture.pcap")
            cap=spawn(UP,"tcpdump","--immediate-mode","-U","-i","fixturepeer","-s","96","-w",pcap,
                      "host","93.184.216.34","or","host","9.9.9.9")
            time.sleep(1)
            require(all(p.poll() is None for p in processes) and cap.poll() is None,"fixture server/capture failed")
            for role in cfg.HOST:
                url="http://"+cfg.HOST[role][2]+":8080/"
                require(local(url)==0,"host root ingress")
                require(local(url,"nobody")!=0,"unprivileged host ingress")
            require(local("http://"+cfg.HOST["private"][1]+":8080/")==0,"host control server")
            require(rt.curl_ns("private","http://"+cfg.HOST["private"][1]+":8080/",3).returncode!=0,"worker host initiation")
            require(rt.curl_ns("private","http://93.184.216.34/",3).returncode==0,"private public TCP route")
            require(rt.curl_ns("private","http://fixture.example/",3).returncode==0,"private DNS route")
            result=rt.call("docker","exec",rt.NAMES["private"],"/bin/wget","-T","4","-qO-","http://fixture.example/",timeout=10)
            require(result.stdout==b"fixture","actual Docker worker DNS/TCP route")
            require(rt.curl_ns("private","http://192.0.2.1/",3).returncode!=0,"private transit/local SSRF block")
            sock="http://"+cfg.TRANSIT["tor"][1]+":9050/"
            require(rt.curl_ns("tor",sock,3).returncode==0,"Tor worker SOCKS TCP reachability")
            require(rt.curl_ns("private",sock,3).returncode!=0,"private to Tor proxy isolation")
            require(rt.curl_ns("tor","http://93.184.216.34/",3).returncode!=0,"Tor worker direct Internet denied")
            require(rt.call("ip","-n",cfg.NS["tor"],"-4","route","get",V["dns"],check=False).returncode!=0,"Tor direct DNS denied")
            time.sleep(1)
            cap.send_signal(signal.SIGINT)
            cap.wait(timeout=10)
            cap=None
            summary=rt.out("tcpdump","-nn","-r",pcap)
            require("192.0.2.2." in summary and "93.184.216.34.80" in summary and "9.9.9.9.53" in summary,
                    "private NAT/DNS not observed on synthetic uplink: "+summary[:3000])
            rt.nip(cfg.NS["uplink"],"route","del","default")
            require(rt.curl_ns("private","http://93.184.216.34/",3).returncode!=0,"private route loss fallback")
            require(rt.curl_ns("tor","http://93.184.216.34/",3).returncode!=0,"Tor route loss fallback")
            # Verify Tor's installed parser against rendered config; no public network/Tor startup.
            torrc=Path(directory)/"torrc"
            torrc.write_text(cfg.torrc(Path(directory)/"tor-data"))
            rt.call("tor","--verify-config","-f",str(torrc))
            print(json.dumps({"status":"passed","synthetic_uplink_only":True,"nftables_real":True,
                              "private_tcp_dns_nat":True,"docker_network_none":True,"packet_capture":True,"path_mtu":V["mtu"],"arp_duplicate_probe":True,"root_only_host_ingress":True,
                              "private_ssrf_local_block":True,"tor_direct_denied":True,
                              "tor_socks_tcp_only":True,"local_route_loss":True,"torrc_parse":True},sort_keys=True))
        finally:
            if cap and cap.poll() is None:
                cap.send_signal(signal.SIGINT)
                cap.wait(timeout=10)
            for p in processes:
                if p.poll() is None:
                    p.terminate()
                    p.wait(timeout=10)
            if prepared:
                if rt.OWNER.exists():
                    rt.stop_post()
                    require(not rt.OWNER.exists(),"ownership marker retained after cleanup")
                    rt.clean_start(V)
                else:
                    rt.cleanup(V)
            if rt.call("docker","image","inspect",IMAGE,check=False).returncode==0:
                rt.call("docker","image","rm",IMAGE,timeout=30)
            if rt.call("ip","link","show","dev","fixturewan",check=False).returncode==0:
                rt.ip("link","del","fixturewan")
            if UP in rt.namespaces():
                rt.ip("netns","del",UP)
            require(not set(cfg.NS.values()).intersection(rt.namespaces()),"fixture namespace leak")
            require(rt.call("nft","list","table","inet",rt.HOST_TABLE,check=False).returncode!=0,"fixture firewall leak")

if __name__=="__main__":
    main()
