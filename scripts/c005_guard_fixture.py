#!/usr/bin/env python3
"""Real nftables UID guard in synthetic namespaces. No production host mutation."""
import os
from pathlib import Path
import pwd
import subprocess as sp
import sys
import time
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tethys_search.fetch_policy import network_guard

def run(*a,check=True,data=None,timeout=10):
    p=sp.run(a,input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    if check and p.returncode:
        raise RuntimeError("fixture command failed: "+p.stderr.decode(errors="replace")[:2000])
    return p

def main():
    assert os.geteuid()==0
    key=uuid.uuid4().hex[:6]
    worker="ts5w"+key;upstream="ts5u"+key
    processes=[]
    try:
        for ns in (worker,upstream):
            run("ip","netns","add",ns)
            run("ip","-n",ns,"link","set","lo","up")
        run("ip","link","add","ts5wa"+key,"type","veth","peer","name","ts5ub"+key)
        run("ip","link","set","ts5wa"+key,"netns",worker)
        run("ip","link","set","ts5ub"+key,"netns",upstream)
        run("ip","-n",worker,"link","set","ts5wa"+key,"name","eth0")
        run("ip","-n",upstream,"link","set","ts5ub"+key,"name","eth0")
        for ns,ip in ((worker,"192.0.2.2/30"),(upstream,"192.0.2.1/30")):
            run("ip","-n",ns,"addr","add",ip,"dev","eth0")
            run("ip","-n",ns,"link","set","eth0","up")
        for addr in ("93.184.216.34","10.10.10.10","9.9.9.9","1.1.1.1"):
            run("ip","-n",upstream,"addr","add",addr+"/32","dev","lo")
        run("ip","-n",worker,"route","add","default","via","192.0.2.1")
        def serve(ns,addr,port):
            p=sp.Popen(["ip","netns","exec",ns,sys.executable,"-m","http.server",str(port),"--bind",addr],
                       stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            processes.append(p)
        serve(upstream,"93.184.216.34",80)
        serve(upstream,"93.184.216.34",8000)
        serve(upstream,"10.10.10.10",80)
        serve(upstream,"9.9.9.9",53)
        serve(upstream,"1.1.1.1",53)
        serve(worker,"127.0.0.1",80)
        time.sleep(.6)
        assert all(p.poll() is None for p in processes)
        def probe(url,nobody=False):
            args=["ip","netns","exec",worker]
            if nobody:
                args+=["runuser","-u","nobody","--"]
            args+=["curl","-q","--silent","--fail","--noproxy","*","--proxy","",
                   "--max-time","2","-o","/dev/null",url]
            return run(*args,check=False).returncode==0
        urls=["http://93.184.216.34/","http://93.184.216.34:8000/","http://10.10.10.10/",
              "http://9.9.9.9:53/","http://1.1.1.1:53/","http://127.0.0.1/"]
        assert all(probe(u) for u in urls),"root control destinations not reachable"
        rules=network_guard(pwd.getpwnam("nobody").pw_uid,"eth0","9.9.9.9").encode()
        run("ip","netns","exec",worker,"nft","-c","-f","-",data=rules)
        run("ip","netns","exec",worker,"nft","-f","-",data=rules)
        observed=[probe(u,True) for u in urls]
        assert observed==[True,False,False,True,False,False],str(observed)
        assert all(probe(u) for u in urls),"unrelated root traffic altered"
        print('{"status":"passed","real_nft_uid_guard":true,"public_http":true,"selected_dns":true,"other_dns_denied":true,"local_ssrf_denied":true,"other_port_denied":true,"other_uid_unchanged":true}')
    finally:
        for p in processes:
            p.terminate()
            p.wait(timeout=5)
        for ns in (worker,upstream):
            run("ip","netns","del",ns,check=False)

if __name__=="__main__":
    main()
