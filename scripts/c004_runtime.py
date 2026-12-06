#!/usr/bin/env python3
"""Root-only C004 runtime. Dedicated namespace topology, no default-host route changes."""
import ipaddress
import json
import os
from pathlib import Path
import pwd
import signal
import socket
import stat
import subprocess as sp
import sys
import time

import c004_config as cfg

STATE=Path("/etc/tethys-search/c004")
RUN=Path("/run/tethys-search-c004")
DATA=Path("/var/lib/tethys-search-c004")
LABEL="org.tethys-search.checkpoint=C004"
NAMES={r:"tethys-search-c004-"+r for r in cfg.HOST}
HOST_TABLE="tethys_c004"
STOP=False
STAGE="startup"
OWNER=STATE/"runtime-owned.json"

class Gate(RuntimeError):
    pass

def require(ok,msg):
    if not ok:
        raise Gate(msg)

def call(*args,timeout=30,data=None,check=True):
    p=sp.run(args,input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    if check and p.returncode:
        raise Gate(Path(args[0]).name+" failed (exit "+str(p.returncode)+")")
    return p

def out(*args,**kw):
    return call(*args,**kw).stdout.decode().strip()

def ip(*args):
    return call("ip",*args)

def nip(ns,*args):
    return ip("-n",ns,*args)

def nex(ns,*args,**kw):
    return call("ip","netns","exec",ns,*args,**kw)

def namespaces():
    return {line.split()[0] for line in out("ip","netns","list").splitlines() if line.strip()}

def nft(ns,body):
    prefix=("ip","netns","exec",ns) if ns else ()
    call(*prefix,"nft","-c","-f","-",data=body.encode())
    call(*prefix,"nft","-f","-",data=body.encode())

def ipv4_only(ns):
    # No global host sysctl changes. IPv6 is unsupported, nft also rejects it.
    for scope in ("all","default"):
        path="/proc/sys/net/ipv6/conf/"+scope+"/disable_ipv6"
        if Path(path).exists():
            nex(ns,"sysctl","-qw","net.ipv6.conf."+scope+".disable_ipv6=1")

def make_pair(a,ans,b,bns,addr_a,addr_b,mtu):
    # Unique temporary names; no interfaces go up before all filters are loaded.
    ip("link","add",a,"type","veth","peer","name",b)
    if ans:
        ip("link","set",a,"netns",ans)
    if bns:
        ip("link","set",b,"netns",bns)
    for ns,dev,addr in ((ans,a,addr_a),(bns,b,addr_b)):
        (nip(ns,"link","set",dev,"mtu",str(mtu)) if ns else ip("link","set",dev,"mtu",str(mtu)))
        (nip(ns,"addr","add",addr+"/30","dev",dev) if ns else ip("addr","add",addr+"/30","dev",dev))

def link_up(ns,dev):
    return nip(ns,"link","set",dev,"up") if ns else ip("link","set",dev,"up")

def wire(v,standard_bridge):
    """Assumes three empty namespaces exist and selected NIC is in host."""
    u=cfg.NS["uplink"]
    for ns in cfg.NS.values():
        ipv4_only(ns)
        link_up(ns,"lo")
    nft(None,cfg.host_rules(standard_bridge))
    for role,ns in ((r,cfg.NS[r]) for r in cfg.HOST):
        nft(ns,cfg.worker_rules(role,v))
    nft(u,cfg.uplink_rules(v))
    # Forwarding is enabled only inside the private transport namespace.
    nex(u,"sysctl","-qw","net.ipv4.ip_forward=1")
    for role,(dev,h,w) in cfg.HOST.items():
        ns=cfg.NS[role]
        peer="ts4ppeer" if role=="private" else "ts4tpeer"
        make_pair(dev,None,peer,ns,h,w,v["mtu"])
        nip(ns,"link","set",peer,"name","host")
        devg,g,p=cfg.TRANSIT[role]
        peer="ts4ptrans" if role=="private" else "ts4ttrans"
        make_pair(devg,u,peer,ns,g,p,v["mtu"])
        nip(ns,"link","set",peer,"name","transit")
        link_up(ns,"host")
        link_up(ns,"transit")
        link_up(u,devg)
        link_up(None,dev)
        if role=="private":
            nip(ns,"route","add","default","via",g,"dev","transit")
    # Tor worker intentionally has no default route.
    ip("link","set",v["nic"],"netns",u)
    ipv4_only(u)
    link_up(u,v["nic"])
    # Probe the candidate address before assigning it; confirm the VLAN has a live gateway separately.
    candidate=str(ipaddress.IPv4Interface(v["address"]).ip)
    nex(u,"arping","-D","-q","-I",v["nic"],"-c","3","-w","4",candidate,timeout=8)
    nip(u,"addr","add",v["address"],"dev",v["nic"])
    nex(u,"arping","-q","-I",v["nic"],"-c","1","-w","5",v["gateway"],timeout=8)
    uplink_default(v)

def route_mtu(route):
    metrics=route.get("metrics",{})
    if isinstance(metrics,list):
        metrics={k:v for m in metrics if isinstance(m,dict) for k,v in m.items()}
    return metrics.get("mtu",route.get("mtu")) if isinstance(metrics,dict) else route.get("mtu")

def uplink_default(v):
    nip(cfg.NS["uplink"],"route","add","default","via",v["gateway"],"dev",v["nic"],"mtu",str(v["mtu"]))

def docker_id(name):
    p=call("docker","inspect","--format","{{.Id}}",name,check=False)
    return p.stdout.decode().strip() if p.returncode==0 else None

def owned(name):
    return out("docker","inspect","--format",'{{index .Config.Labels "org.tethys-search.checkpoint"}}',name)=="C004"

def settings_file(path,content,mode=0o600):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"w") as f:
        os.fchmod(f.fileno(),mode)
        f.write(content)
        f.flush()
        os.fsync(f.fileno())

def setup_worker(role,image,entry,v):
    name=NAMES[role]
    ready=RUN/role
    ready.mkdir(mode=0o755)
    ready.chmod(0o755)
    dns=v["dns"] if role=="private" else "127.0.0.1"
    command=["docker","run","-d","--name",name,"--label",LABEL,
             "--network","none","--dns",dns,"--restart","no",
             "--memory","1024m","--memory-swap","1024m","--pids-limit","128",
             "--cap-drop","NET_RAW","--cap-drop","NET_ADMIN","--log-driver","none",
             "--security-opt","no-new-privileges",
             "--env-file",str(STATE/role/"secret.env"),
             "--mount","type=bind,src="+str(STATE/role/"settings")+",dst=/etc/searxng",
             "--mount","type=bind,src="+str(ready)+",dst=/run/tethys-ready,readonly",
             "--tmpfs","/var/cache/searxng:rw,nosuid,nodev,size=64m",
             "--entrypoint","/bin/sh",image,"-c",
             'while [ ! -f /run/tethys-ready/ready ]; do sleep 0.2; done; exec "$@"',
             "tethys-c004",*entry]
    call(*command,timeout=120)
    require(owned(name),"container ownership differs")
    pid=int(out("docker","inspect","--format","{{.State.Pid}}",name))
    require(pid>1,"worker not running")
    require(out("docker","inspect","--format","{{.HostConfig.NetworkMode}}",name)=="none",
            "worker network mode not none")
    ip("netns","attach",cfg.NS[role],str(pid))
    # Docker none may still populate resolv.conf from host; require exact intended resolver.
    resolv=out("docker","exec",name,"cat","/etc/resolv.conf")
    names=[line.split()[1] for line in resolv.splitlines() if line.startswith("nameserver ")]
    require(names==[dns],"worker DNS not exclusively selected resolver")

def setup_probe_dns(v):
    # ip netns exec bind-mounts these only in the probe mount namespace.
    for role in cfg.NS:
        p=Path("/etc/netns")/cfg.NS[role]
        p.mkdir(mode=0o755,parents=True)
        dns=v["dns"] if role=="private" else "127.0.0.1"
        settings_file(p/"resolv.conf","nameserver "+dns+"\noptions timeout:2 attempts:1\n",0o644)
        settings_file(p/"nsswitch.conf","hosts: files dns\n",0o644)

def curl_ns(role,url,timeout=20,proxy=None):
    cmd=["curl","-q","--silent","--show-error","--fail","--ipv4","--connect-timeout","8",
         "--max-time",str(timeout),"--max-filesize","1048576",
         "--noproxy","" if proxy else "*","--proxy",proxy or "",url]
    return nex(cfg.NS[role],*cmd,timeout=timeout+5,check=False)

def container_exit(name):
    interpreter=out("docker","exec",name,"/bin/sh","-c","command -v python3 || command -v python")
    require(interpreter.startswith("/"),"worker probe Python unavailable")
    script='import urllib.request; o=urllib.request.build_opener(urllib.request.ProxyHandler({})); print(o.open("https://api.ipify.org",timeout=12).read(128).decode().strip())'
    p=call("docker","exec",name,interpreter,"-c",script,timeout=20,check=False)
    require(p.returncode==0,"worker egress/DNS probe failed")
    return cfg.public(p.stdout.decode().strip())

def private_exit(v):
    # Use container's own resolver/mount namespace; never the host NSS socket.
    require(container_exit(NAMES["private"])==v["expected_exit"],"private exit IPv4 mismatch")

def tor_probe():
    proxy="socks5h://"+cfg.TRANSIT["tor"][1]+":9050"
    p=curl_ns("tor","https://check.torproject.org/api/ip",25,proxy)
    if p.returncode:
        return False
    try:
        row=json.loads(p.stdout)
        return row.get("IsTor") is True and bool(cfg.public(row["IP"]))
    except (ValueError,KeyError,TypeError):
        return False

def worker_diagnostics():
    rows={}
    for role,name in NAMES.items():
        try:
            if not docker_id(name):
                rows[role]={"exists":False}
                continue
            require(owned(name),"foreign worker")
            state=json.loads(out("docker","inspect","--format","{{json .State}}",name))
            rows[role]={"exists":True,"running":state.get("Running") is True,
                        "oom_killed":state.get("OOMKilled") is True,
                        "exit_code":int(state.get("ExitCode",-1))}
        except (Gate,OSError,ValueError,TypeError,sp.TimeoutExpired):
            rows[role]={"diagnostic_unavailable":True}
    return rows

def ready_http(role,timeout=90):
    _,_,w=cfg.HOST[role]
    until=time.monotonic()+timeout
    while time.monotonic()<until and not STOP:
        p=call("curl","-q","--silent","--fail","--noproxy","*","--proxy","",
               "--connect-timeout","2","--max-time","3","-o","/dev/null",
               "http://"+w+":8080/config",check=False,timeout=5)
        if p.returncode==0:
            return
        time.sleep(1)
    raise Gate(role+" core readiness timed out")

def cleanup(v):
    # Docker stop/removal first; never touch a non-C004 container.
    errors=[]
    for role,name in NAMES.items():
        try:
            if docker_id(name):
                require(owned(name),"foreign container name collision")
                call("docker","rm","-f",name,timeout=30)
        except (Gate,OSError,sp.TimeoutExpired):
            errors.append("worker_cleanup")
    current=namespaces()
    u=cfg.NS["uplink"]
    if u in current:
        # Supervisor stops its Tor child before this routine. Refuse unknown processes.
        if out("ip","netns","pids",u):
            errors.append("uplink_processes_remain")
        elif nip_probe(u,v["nic"]):
            try:
                nip(u,"link","set",v["nic"],"down")
                nip(u,"addr","flush","dev",v["nic"])
                nip(u,"link","set",v["nic"],"netns","1")
            except (Gate,OSError):
                errors.append("nic_restore")
    if not errors:
        for ns in cfg.NS.values():
            if ns in namespaces():
                require(not out("ip","netns","pids",ns),"C004 namespace still has processes")
        for ns in cfg.NS.values():
            if ns in namespaces():
                ip("netns","del",ns)
        for dev in ("ts4ph","ts4th","ts4ppeer","ts4tpeer","ts4pg","ts4tg","ts4ptrans","ts4ttrans"):
            if call("ip","link","show","dev",dev,check=False).returncode==0:
                p=call("ip","link","del",dev,check=False)
                if p.returncode:
                    # Peer veth disappears asynchronously as the Docker namespace is released.
                    for _ in range(20):
                        if call("ip","link","show","dev",dev,check=False).returncode!=0:
                            break
                        time.sleep(0.1)
                    else:
                        raise Gate("C004 veth cleanup incomplete")
        if call("nft","list","table","inet",HOST_TABLE,check=False).returncode==0:
            call("nft","delete","table","inet",HOST_TABLE)
        for role in cfg.NS:
            d=Path("/etc/netns")/cfg.NS[role]
            for filename in ("resolv.conf","nsswitch.conf"):
                (d/filename).unlink(missing_ok=True)
            if d.exists():
                d.rmdir()
    require(not errors,"C004 cleanup incomplete: "+",".join(sorted(set(errors))))

def nip_probe(ns,dev):
    return call("ip","-n",ns,"link","show","dev",dev,check=False).returncode==0

def clean_start(v):
    require(not set(cfg.NS.values()).intersection(namespaces()),"C004 namespace already exists")
    require(not any(docker_id(n) for n in NAMES.values()),"C004 container already exists")
    require(call("nft","list","table","inet",HOST_TABLE,check=False).returncode!=0,"C004 firewall already exists")
    require(not any((Path("/etc/netns")/ns).exists() for ns in cfg.NS.values()),"C004 DNS namespace path exists")
    require(not any(call("ip","link","show","dev",dev,check=False).returncode==0
        for dev in ("ts4ph","ts4th","ts4ppeer","ts4tpeer","ts4pg","ts4tg","ts4ptrans","ts4ttrans")),"C004 link collision")
    links=json.loads(out("ip","-j","link","show","dev",v["nic"]))
    require(len(links)==1 and links[0].get("link_type")=="ether" and not links[0].get("master")
            and "UP" not in links[0].get("flags",[]),"dedicated NIC must be down and unenslaved")
    require(links[0].get("mtu",0)>=v["mtu"],"dedicated NIC MTU below configured path MTU")
    addresses=json.loads(out("ip","-j","addr","show","dev",v["nic"]))[0].get("addr_info",[])
    require(not addresses,"dedicated NIC must have no addresses")
    routes=json.loads(out("ip","-j","-4","route","show","table","all"))
    for route in routes:
        require(route.get("dev")!=v["nic"],"dedicated NIC has a host route")
        dst=route.get("dst","default")
        if dst!="default":
            require(not ipaddress.IPv4Network(dst,strict=False).overlaps(cfg.LAB),"internal lab address collision")

def stop_signal(*_):
    global STOP
    STOP=True

def runtime_report(status,reason=None):
    row={"stage":STAGE,"status":status}
    if reason:
        row["reason"]=reason
    target=STATE/"last-runtime.json"
    temp=STATE/(".runtime-"+str(os.getpid()))
    if temp.exists():
        temp.unlink()
    settings_file(temp,json.dumps(row,sort_keys=True)+"\n")
    os.replace(temp,target)

def take_notify_socket():
    # Remove from inherited environment before launching ANY child, especially Tor.
    return os.environ.pop("NOTIFY_SOCKET",None)

def notify_ready(address):
    require(bool(address),"systemd notification socket missing")
    target="\0"+address[1:] if address.startswith("@") else address
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sock:
        sock.connect(target)
        sock.sendall(b"READY=1")

def mark_owned(v):
    settings_file(OWNER,json.dumps({"config":v},sort_keys=True)+"\n")

def cleanup_owned(v):
    if not OWNER.exists():
        return
    st=OWNER.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode & 0o077,"unsafe runtime ownership marker")
    require(json.loads(OWNER.read_text())=={"config":v},"runtime ownership marker differs")
    cleanup(v)
    clean_start(v)
    OWNER.unlink()

def stop_post():
    if not OWNER.exists():
        return
    meta=json.loads((STATE/"runtime.json").read_text())
    cleanup_owned(cfg.validate(meta["config"]))

def supervise():
    global STAGE
    notify_socket=take_notify_socket()
    meta=json.loads((STATE/"runtime.json").read_text())
    v=cfg.validate(meta["config"])
    image=meta["image"]
    bridge=meta["standard_bridge"]
    STAGE="preflight"
    clean_start(v)
    mark_owned(v)
    runtime_report("starting")
    # No unrelated objects are removed if the initial collision checks failed.
    tor=None
    try:
        STAGE="worker_network_none"
        for role in cfg.HOST:
            setup_worker(role,image,meta["entry"],v)
        ip("netns","add",cfg.NS["uplink"])
        setup_probe_dns(v)
        STAGE="namespace_wiring"
        wire(v,bridge)
        STAGE="private_exit"
        private_exit(v)
        STAGE="tor_bootstrap"
        account=pwd.getpwnam("debian-tor")
        torrc=RUN/"torrc"
        settings_file(torrc,cfg.torrc(DATA/"tor"),0o644)
        # Tor runs without root privileges inside the dedicated egress namespace.
        torcmd=["ip","netns","exec",cfg.NS["uplink"],"setpriv","--reuid="+str(account.pw_uid),
                "--regid="+str(account.pw_gid),"--init-groups","--no-new-privs","/usr/bin/tor","-f",str(torrc)]
        call(*torcmd,"--verify-config",timeout=30)
        tor=sp.Popen(torcmd,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        deadline=time.monotonic()+180
        while not STOP and time.monotonic()<deadline and tor.poll() is None:
            if tor_probe():
                break
            time.sleep(3)
        else:
            raise Gate("Tor bootstrap or verified exit probe failed")
        STAGE="worker_readiness"
        for role in cfg.HOST:
            settings_file(RUN/role/"ready","ready\n",0o444)
        for role in cfg.HOST:
            ready_http(role)
        STAGE="running"
        runtime_report("ready")
        notify_ready(notify_socket)
        while not STOP:
            require(tor.poll() is None,"Tor process exited; stopping private profiles")
            for name in NAMES.values():
                require(out("docker","inspect","--format","{{.State.Running}}",name)=="true",
                        "profile worker exited")
            time.sleep(2)
    finally:
        if tor and tor.poll() is None:
            tor.terminate()
            try:
                tor.wait(timeout=15)
            except sp.TimeoutExpired:
                tor.kill()
                tor.wait(timeout=5)
        cleanup_owned(v)

if __name__=="__main__":
    os.umask(0o077)
    signal.signal(signal.SIGTERM,stop_signal)
    signal.signal(signal.SIGINT,stop_signal)
    try:
        if sys.argv[1:]==["cleanup"]:
            stop_post()
        elif not sys.argv[1:]:
            supervise()
        else:
            raise Gate("unknown runtime action")
    except (Gate,OSError,ValueError,KeyError,TypeError,sp.TimeoutExpired) as exc:
        # Gate messages are controlled labels. Never print raw config or process stderr.
        try:
            runtime_report("failed",str(exc) if isinstance(exc,Gate) else type(exc).__name__)
        except (OSError,ValueError):
            pass
        print("C004 runtime failed",type(exc).__name__,str(exc) if isinstance(exc,Gate) else "",flush=True)
        sys.exit(1)
