#!/usr/bin/env python3
"""C004 operator transaction. No router/PVE/standard core mutation."""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import stat
import subprocess as sp
import sys
import time
import urllib.parse

import c002 as base
import c003_config
import c004_config as cfg
import c004_runtime as rt

RECEIPT=Path("/var/lib/tethys-search/acceptance/C004.json")
C003=RECEIPT.with_name("C003.json")
C003_REV="1acb787cfb11ac8b511f9a1824ae82b2192ec932"
RECOVERY_REV="4740aba045f99841b367af6dc9740b51492349c6"
LIB=Path("/usr/local/lib/tethys-search-c004")
UNIT=Path("/etc/systemd/system/tethys-search-c004.service")
SERVICE=UNIT.name
UNIT_TEXT="""[Unit]
Description=Tethys Search C004 private IPv4 and Tor profiles
After=network-online.target docker.service nftables.service
Wants=network-online.target
BindsTo=docker.service
PartOf=docker.service
[Service]
Type=notify
NotifyAccess=main
RuntimeDirectory=tethys-search-c004
RuntimeDirectoryMode=0755
ExecStart=/usr/bin/python3 /usr/local/lib/tethys-search-c004/c004_runtime.py
ExecStopPost=/usr/bin/python3 /usr/local/lib/tethys-search-c004/c004_runtime.py cleanup
TimeoutStartSec=720
TimeoutStopSec=150
KillMode=mixed
Restart=no
MemoryMax=512M
MemorySwapMax=0
TasksMax=128
[Install]
WantedBy=multi-user.target docker.service
"""
ERRORS=(base.GateError,rt.Gate,OSError,ValueError,KeyError,TypeError,RuntimeError,sp.TimeoutExpired)

def require(ok,msg):
    base.require(ok,msg)

def safe_json(p,root=True):
    st=p.lstat()
    require(stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022 and st.st_size<=65536
            and (not root or st.st_uid==0),"untrusted configuration/receipt")
    return json.loads(p.read_text())

def ask():
    require(sys.stdin.isatty(),"interactive input or --config required")
    print("C004: dedicated unmanaged/down NIC; existing private transit router must be fail-closed.")
    print("Only IPv4 supported. No remote router, PVE or standard changes are made.")
    print("Available interface names (no addresses):")
    for p in sorted(Path("/sys/class/net").iterdir()):
        if p.name!="lo":
            print("  "+p.name)
    raw={}
    for key,label in (("nic","Dedicated second NIC"),("address","Private transit IPv4/prefix"),
                      ("gateway","Private transit gateway IPv4"),("dns","Public IPv4 DNS via VPS"),
                      ("expected_exit","Expected public VPS exit IPv4")):
        raw[key]=input(label+": ").strip()
    raw["mtu"]=int(input("Private path MTU [1400]: ").strip() or "1400")
    raw["blocked_public"]=[p.strip() for p in input("Extra protected public IPv4 CIDRs (comma separated, optional): ").split(",") if p.strip()]
    raw["router_fail_closed_confirmed"]=input("Router private transit is fail-closed on tunnel loss (type YES): ")=="YES"
    return cfg.validate(raw)

def standard_state():
    cid=base.inspect_core()
    require(rt.out("systemctl","is-active","tethys-search-ingress.service")=="active","C003 ingress inactive")
    current=base.STATE/"core-config/settings.yml"
    expected=c003_config.settings_candidate((base.DEPLOY/"settings.wikidata.yml.example").read_text())
    require(current.read_text()==expected,"standard settings differ from accepted C003")
    networks=json.loads(rt.out("docker","inspect","--format","{{json .NetworkSettings.Networks}}",cid))
    require(len(networks)==1,"standard network inventory changed")
    n=next(iter(networks))
    info=json.loads(rt.out("docker","network","inspect",n))[0]
    require(info.get("Driver")=="bridge" and info.get("EnableIPv6") is False,"standard network must be IPv4-only bridge")
    bridge=info.get("Options",{}).get("com.docker.network.bridge.name") or ("docker0" if n=="bridge" else "br-"+info["Id"][:12])
    require(cfg.IFACE.fullmatch(bridge) and Path("/sys/class/net",bridge).exists(),"standard bridge not found")
    return cid,bridge,base.fingerprint()

def standard_exit(cid):
    return rt.container_exit(cid)

def preflight(v,resume=False):
    require(os.geteuid()==0,"operator sudo required")
    revision=base.check_target()
    prior=safe_json(C003)
    require(prior.get("revision")==C003_REV and prior.get("status")=="edge_checked"
            and prior.get("image")==base.image_ref()
            and prior.get("ingress",{}).get("cross_role_denied") is True
            and prior.get("edge",{}).get("cross_role_denied") is True,"C003 VM/edge evidence missing")
    if not resume:
        require(not any(p.exists() or p.is_symlink() for p in (rt.STATE,rt.DATA,rt.RUN,LIB,UNIT,RECEIPT)),
                "C004 state exists; use verify/rollback, no automatic overwrite")
    else:
        require(not rt.RUN.exists() and not rt.RUN.is_symlink(),"C004 runtime directory remains")
    for name in ("ip","nft","docker","curl","setpriv","systemd-notify","sysctl"):
        require(shutil.which(name),"required command missing: "+name)
    require(shutil.disk_usage("/").free>=3*1024**3,"less than 3 GiB disk free")
    mem={}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k,_,val=line.partition(":")
        if k in ("MemTotal","MemAvailable"):
            mem[k]=int(val.split()[0])//1024
    require(mem.get("MemTotal",0)>=5500 and mem.get("MemAvailable",0)>=2600,
            "insufficient guest RAM/headroom for two 1 GiB workers")
    rt.clean_start(v)
    cid,bridge,fingerprint=standard_state()
    require(v["nic"]!=bridge,"selected NIC is standard Docker bridge")
    require(standard_exit(cid)!=v["expected_exit"],"expected private exit equals observed standard exit")
    require(rt.call("systemctl","is-active","--quiet",SERVICE,check=False).returncode!=0,"C004 service already active")
    image=base.image_ref()
    entry=json.loads(rt.out("docker","image","inspect","--format","{{json .Config}}",image))
    argv=(entry.get("Entrypoint") or [])+(entry.get("Cmd") or [])
    require(bool(argv) and all(isinstance(s,str) and s for s in argv),"pinned image entrypoint not usable")
    tests=json.loads(base.run([sys.executable,str(base.ROOT/"scripts/offline_check.py")],timeout=90))
    require(tests["status"]=="passed","offline suite failed")
    return revision,cid,bridge,fingerprint,argv,tests

def tor_install():
    # Avoid starting the distribution's unisolated Tor instance. Never stop an existing Tor.
    require(rt.call("pgrep","-x","tor",check=False).returncode==1,"existing Tor process or pgrep failure")
    if not Path("/usr/bin/tor").exists():
        for unit in ("tor.service","tor@default.service"):
            rt.call("systemctl","mask",unit)
        rt.call("apt-get","update",timeout=180)
        rt.call("apt-get","install","-y","--no-install-recommends","tor",timeout=300)
    for unit in ("tor.service","tor@default.service"):
        require(rt.call("systemctl","is-active","--quiet",unit,check=False).returncode!=0,
                "distribution Tor service active")
        enabled=rt.call("systemctl","is-enabled",unit,check=False).stdout.decode().strip()
        require(enabled in ("masked","disabled","static","not-found",""),"distribution Tor service enabled")
    require(rt.call("pgrep","-x","tor",check=False).returncode==1,"unexpected Tor process after install")
    if not shutil.which("arping"):
        rt.call("apt-get","install","-y","--no-install-recommends","iputils-arping",timeout=180)
    require("iputils" in rt.out("arping","-V").lower(),"iputils arping required for duplicate address detection")
    account=pwd.getpwnam("debian-tor")
    return account,rt.out("dpkg-query","-W","-f=${Version}","tor")

def prepare(v,bridge,entry,account):
    rt.STATE.mkdir(mode=0o700)
    LIB.mkdir(mode=0o755)
    LIB.chmod(0o755)
    rt.DATA.mkdir(mode=0o755)
    rt.DATA.chmod(0o755)
    d=rt.DATA/"tor"
    d.mkdir(mode=0o700)
    os.chown(d,account.pw_uid,account.pw_gid)
    for filename in ("c004_config.py","c004_runtime.py"):
        rt.settings_file(LIB/filename,(base.ROOT/"scripts"/filename).read_text(),0o644)
    meta={"config":v,"image":base.image_ref(),"standard_bridge":bridge,"entry":entry}
    rt.settings_file(rt.STATE/"runtime.json",json.dumps(meta,sort_keys=True)+"\n")
    baseline=(base.STATE/"core-config/settings.yml").read_text()
    for role in cfg.HOST:
        p=rt.STATE/role
        p.mkdir(mode=0o700)
        (p/"settings").mkdir(mode=0o755)
        (p/"settings").chmod(0o755)
        rt.settings_file(p/"settings/settings.yml",cfg.settings(baseline,role),0o644)
        rt.settings_file(p/"secret.env","SEARXNG_SECRET="+secrets.token_hex(32)+"\n")
    rt.settings_file(UNIT,UNIT_TEXT,0o644)
    rt.call("systemctl","daemon-reload")

def supported_recovery(old):
    return (old.get("checkpoint")=="C004" and old.get("revision")==RECOVERY_REV
            and old.get("status")=="failed" and old.get("failed_stage")=="search"
            and old.get("error_type")=="GateError"
            and old.get("reason")=="private local core HTTP probe failed"
            and old.get("service_stopped") is True and old.get("standard_unchanged") is True
            and old.get("checks",{}).get("tor_exit_verified") is True
            and old.get("checks",{}).get("private_exit_expected") is True)

def trusted_file(path,owners=(0,)):
    st=path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid in owners and not st.st_mode & 0o022
            and st.st_size<=1024*1024,"unsafe retained C004 file")
    return path.read_bytes()

def trusted_dir(path,owners=(0,),private=False):
    st=path.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid in owners and not st.st_mode & (0o077 if private else 0o022),
            "unsafe retained C004 directory")

def recover():
    require(os.geteuid()==0,"operator sudo required")
    base.check_target()
    old=safe_json(RECEIPT)
    require(supported_recovery(old) and old.get("image")==base.image_ref(),"not the supported restored C004 attempt")
    for d in (rt.STATE,*(rt.STATE/r for r in cfg.HOST)):
        trusted_dir(d,private=True)
    for d in (rt.DATA,LIB):
        trusted_dir(d)
    # The pinned upstream entrypoint chowns its mounted config directory to searxng.
    # Accept only root or the actual image account under the root-private parent.
    standard=base.inspect_core()
    app_uid=int(rt.out("docker","exec",standard,"id","-u","searxng"))
    require(app_uid>0,"unexpected SearXNG application UID")
    owners=(0,app_uid)
    legacy=UNIT_TEXT.replace("NotifyAccess=main","NotifyAccess=all").replace("ExecStopPost=/usr/bin/python3 /usr/local/lib/tethys-search-c004/c004_runtime.py cleanup\n","")
    require(trusted_file(UNIT)==legacy.encode(),"managed C004 unit differs")
    for name in ("c004_config.py","c004_runtime.py"):
        previous=rt.call("git","-C",str(base.ROOT),"show",RECOVERY_REV+":scripts/"+name).stdout
        require(trusted_file(LIB/name)==previous,"installed runtime differs from applied revision")
    meta=safe_json(rt.STATE/"runtime.json")
    require(meta.get("image")==base.image_ref(),"retained image differs")
    v=cfg.validate(meta["config"])
    baseline=(base.STATE/"core-config/settings.yml").read_text()
    for role in cfg.HOST:
        trusted_dir(rt.STATE/role/"settings",owners)
        require(trusted_file(rt.STATE/role/"settings/settings.yml",owners)==cfg.settings(baseline,role).encode(),
                "retained worker settings differ")
        secret=trusted_file(rt.STATE/role/"secret.env")
        require(len(secret)==80 and secret.startswith(b"SEARXNG_SECRET=") and secret.endswith(b"\n")
                and all(c in b"0123456789abcdef" for c in secret[15:-1]),"invalid retained worker secret")
    require(not (rt.STATE/("failed-C004-"+RECOVERY_REV[:7]+".json")).exists(),"recovery already attempted")
    return v,old,meta

def legacy_cleanup(v,meta):
    """Recover only the known orphan topology from the validated prior receipt."""
    state=rt.out("systemctl","show",SERVICE,"-p","ActiveState","--value")
    require(state in ("failed","inactive"),"legacy C004 supervisor still active")
    require(rt.out("systemctl","show",SERVICE,"-p","MainPID","--value")=="0","legacy C004 main process still exists")
    require(not rt.OWNER.exists(),"unexpected runtime ownership marker")
    current=set(cfg.NS.values()).intersection(rt.namespaces())
    if not current:
        rt.clean_start(v)
        return False
    require(current==set(cfg.NS.values()),"unexpected partial legacy namespace topology")
    expected={"uplink":{"lo",v["nic"],"ts4pg","ts4tg"},"private":{"lo","host","transit"},"tor":{"lo","host","transit"}}
    for role,ns in cfg.NS.items():
        links=json.loads(rt.out("ip","-n",ns,"-j","link","show"))
        require({x["ifname"] for x in links}==expected[role],"legacy namespace interface inventory differs")
    require(not rt.out("ip","netns","pids",cfg.NS["uplink"]),"legacy uplink still has processes")
    require(rt.call("ip","link","show","dev",v["nic"],check=False).returncode!=0,"dedicated NIC unexpectedly present on host")
    for role,name in rt.NAMES.items():
        require(rt.docker_id(name) and rt.owned(name),"legacy worker ownership differs")
        info=json.loads(rt.out("docker","inspect",name))[0]
        require(info["Config"]["Image"]==meta["image"] and info["HostConfig"]["NetworkMode"]=="none"
                and info["State"]["Running"] is True,"legacy worker metadata differs")
        pid=int(info["State"]["Pid"])
        require(pid>1 and os.stat("/proc/"+str(pid)+"/ns/net").st_ino==os.stat("/run/netns/"+cfg.NS[role]).st_ino,
                "legacy worker namespace identity differs")
    require(rt.call("nft","list","table","inet",rt.HOST_TABLE,check=False).returncode==0,"legacy host firewall missing")
    # Keep firewall in place until the dedicated containers stop and NIC returns down.
    rt.cleanup(v)
    rt.clean_start(v)
    return True

def replace_runtime():
    for name in ("c004_config.py","c004_runtime.py"):
        p=LIB/name
        tmp=LIB/("."+name+".next")
        rt.settings_file(tmp,(base.ROOT/"scripts"/name).read_text(),0o644)
        os.replace(tmp,p)
    tmp=UNIT.with_name("."+UNIT.name+".next")
    rt.settings_file(tmp,UNIT_TEXT,0o644)
    os.replace(tmp,UNIT)
    rt.call("systemctl","daemon-reload")
    rt.call("systemctl","reset-failed",SERVICE)

def parse_http(p,role,label):
    # The body and arbitrary response headers never leave this process.
    body,sep,tail=p.stdout.rpartition(b"\nC004HTTP:")
    row={"profile":role,"probe":label,"curl_exit":p.returncode,"http_status":0,"elapsed_ms":None,"json_content":False}
    if sep:
        fields=tail.decode(errors="replace").split("\t",2)
        if len(fields)==3:
            try:
                status=int(fields[0])
                ms=round(float(fields[1])*1000)
                if 0<=status<=599 and 0<=ms<=60000:
                    row.update(http_status=status,elapsed_ms=ms,json_content=fields[2].split(";",1)[0].strip().lower()=="application/json")
            except (ValueError,OverflowError):
                pass
    return row,body

def profile_get(role,path,report,label,fields=None):
    w=cfg.HOST[role][2]
    cmd=["curl","-q","--silent","--show-error","--noproxy","*","--proxy","",
         "--connect-timeout","5","--max-time","45","--max-filesize","4194304",
         "--header","Accept: application/json","--write-out","\nC004HTTP:%{http_code}\t%{time_total}\t%{content_type}"]
    if fields is not None:
        cmd+=["--data",urllib.parse.urlencode(fields)]
    p=rt.call(*cmd,"http://"+w+":8080"+path,timeout=50,check=False)
    row,body=parse_http(p,role,label)
    report.setdefault("http_probes",[]).append(row)
    report_save(report)
    require(row["curl_exit"]==0 and row["http_status"]==200,
            role+" "+label+" HTTP "+str(row["http_status"])+" curl exit "+str(row["curl_exit"]))
    require(row["json_content"],role+" "+label+" unexpected content type")
    obj=json.loads(body)
    require(isinstance(obj,dict),role+" "+label+" unexpected JSON shape")
    return obj

def profile_search(role,engine,query,report,label=None):
    fields={"q":query,"engines":engine,"format":"json","language":"en"}
    row=profile_get(role,"/search",report,label or engine,fields=fields)
    rows=row.get("results",[])
    accepted=sum(isinstance(r,dict) and (r.get("engine")==engine or engine in r.get("engines",[])) for r in rows)
    return {"engine":engine,"results":len(rows),"attributed":accepted,
            "unresponsive":len(row.get("unresponsive_engines",[])),"ok":accepted>0}

def route_absent(ns,addr):
    return rt.call("ip","-n",ns,"-4","route","get",addr,check=False).returncode!=0

def namespace_gates(v):
    checks={}
    u=cfg.NS["uplink"]
    p=cfg.NS["private"]
    t=cfg.NS["tor"]
    for role in cfg.HOST:
        ns=cfg.NS[role]
        links=json.loads(rt.out("ip","-n",ns,"-j","link","show"))
        require({x["ifname"] for x in links}=={"lo","host","transit"},role+" unexpected network interfaces")
        require(all(x["mtu"]==v["mtu"] for x in links if x["ifname"]!="lo"),role+" path MTU differs")
        ipv6=json.loads(rt.out("ip","-n",ns,"-j","-6","addr","show"))
        require(not any(x.get("addr_info") for x in ipv6),role+" IPv6 address exists")
        require(rt.out("docker","inspect","--format","{{.HostConfig.NetworkMode}}",rt.NAMES[role])=="none",
                role+" Docker network mode changed")
    routes=json.loads(rt.out("ip","-n",u,"-j","-4","route","show","default"))
    require(len(routes)==1 and rt.route_mtu(routes[0])==v["mtu"],"uplink default route MTU differs")
    checks["path_mtu"]=v["mtu"]
    require(route_absent(t,"1.1.1.1"),"Tor worker has direct IPv4 route")
    require(route_absent(t,v["dns"]),"Tor worker can route to direct DNS")
    checks["tor_no_default_or_direct_dns"]=True
    # Block test reaches a real namespace boundary, not a local mock HTTP response.
    for role in cfg.HOST:
        g=cfg.HOST[role][1]
        r=rt.curl_ns(role,"http://"+g+":8080",3)
        require(r.returncode!=0,role+" can initiate host connections")
    checks["worker_host_initiation_denied"]=True
    rt.private_exit(v)
    require(rt.tor_probe(),"Tor exit verification failed")
    checks["private_exit_expected"]=True
    checks["tor_exit_verified"]=True
    # Test local route withdrawal. This does NOT simulate the external router tunnel failure.
    rt.nip(u,"route","del","default","via",v["gateway"],"dev",v["nic"])
    try:
        require(route_absent(u,"1.1.1.1") and route_absent(u,v["dns"]),"uplink still has Internet/DNS route")
        require(rt.curl_ns("private","https://1.1.1.1",4).returncode!=0,"private route withdrawal leaked")
        proxy="socks5h://"+cfg.TRANSIT["tor"][1]+":9050"
        require(rt.curl_ns("tor","https://check.torproject.org/api/ip",5,proxy).returncode!=0,
                "Tor route withdrawal unexpectedly connected")
        checks["local_route_withdrawal_fail_closed"]=True
    finally:
        rt.uplink_default(v)
    # Simulate unreachable SOCKS while private route remains intact.
    g=cfg.TRANSIT["tor"][1]
    rt.nex(t,"nft","insert","rule","inet","tethys_worker","output","ip","daddr",g,"tcp","dport","9050","counter","reject","comment","c004-socks-test")
    try:
        require(rt.curl_ns("tor","https://check.torproject.org/api/ip",5,"socks5h://"+g+":9050").returncode!=0,
                "Tor SOCKS unavailable test failed")
        require(route_absent(t,"1.1.1.1"),"Tor direct fallback route exists")
        checks["socks_unavailable_no_direct_fallback"]=True
    finally:
        data=json.loads(rt.nex(t,"nft","-a","-j","list","chain","inet","tethys_worker","output").stdout)
        handles=[r["rule"]["handle"] for r in data["nftables"] if "rule" in r and r["rule"].get("comment")=="c004-socks-test"]
        require(len(handles)==1,"cannot safely remove temporary SOCKS probe rule")
        rt.nex(t,"nft","delete","rule","inet","tethys_worker","output","handle",str(handles[0]))
    rt.private_exit(v)
    # Tor circuits may have been discarded on route withdrawal; bounded recovery probe.
    deadline=time.monotonic()+120
    while time.monotonic()<deadline:
        if rt.tor_probe():
            checks["tor_recovered"]=True
            break
        time.sleep(3)
    require(checks.get("tor_recovered") is True,"Tor did not recover")
    return checks

def check_standard(cid,fingerprint):
    after,_,f=standard_state()
    require(after==cid and f==fingerprint,"standard container identity/config changed")
    base.smoke.ready()

def report_save(report):
    base.RECEIPT=RECEIPT
    base.save_receipt(report)

def apply(args,resume=False):
    old=None
    if resume:
        v,old,meta=recover()
        original_cid,_,original_fingerprint=standard_state()
        legacy_cleaned=legacy_cleanup(v,meta)
        check_standard(original_cid,original_fingerprint)
    else:
        v=cfg.validate(safe_json(args.config)) if args.config else ask()
    revision,cid,bridge,fingerprint,argv,tests=preflight(v,resume)
    if resume:
        require(meta=={"config":v,"image":base.image_ref(),"standard_bridge":bridge,"entry":argv},"retained runtime metadata differs")
        rt.settings_file(rt.STATE/("failed-C004-"+RECOVERY_REV[:7]+".json"),json.dumps(old,sort_keys=True)+"\n")
    report={"checkpoint":"C004","revision":revision,"image":base.image_ref(),
            "status":"in_progress","offline_tests":tests,"checks":{}}
    if resume:
        report["resumed_from"]=old["revision"]
        report["previous_network_checks"]=old["checks"]
        report["legacy_orphans_cleaned"]=legacy_cleaned
    report_save(report)
    stage="tor_package"
    prepared=False
    try:
        account,version=tor_install()
        report["tor_package"]=version
        stage="prepare"
        if resume:
            replace_runtime()
        else:
            prepare(v,bridge,argv,account)
        prepared=True
        stage="start"
        rt.call("systemctl","start",SERVICE,timeout=750)
        require(rt.out("systemctl","is-active",SERVICE)=="active","C004 service inactive")
        require(safe_json(rt.STATE/"last-runtime.json")=={"stage":"running","status":"ready"},"supervisor readiness receipt missing")
        stage="search_before_faults"
        report["search"]={}
        allowed={"bing","brave","duckduckgo","wikipedia","wikidata","github","arxiv",
                 "bing images","bing news","hackernews","ahmia"}
        for role in cfg.HOST:
            names={e["name"] for e in profile_get(role,"/config",report,"config")["engines"]}
            require(names and names<=allowed and "wikipedia" in names,role+" engine inventory changed")
            require(("ahmia" in names)==(role=="tor"),role+" onion engine inventory differs")
            probes=[]
            report["search"][role]=probes
            for engine,query in (("wikipedia","FreeBSD"),("bing","FreeBSD documentation")):
                probes.append(profile_search(role,engine,query,report))
                report_save(report)
            if role=="tor":
                # One fixed benign onion-index query. Zero results remains a documented limitation.
                probes.append(profile_search(role,"ahmia","privacy",report))
            report["search"][role]=probes
            require(any(r["ok"] for r in probes[:2]),role+" no tested clearnet engine returned results")
        stage="network"
        report["checks"]=namespace_gates(v)
        report["checks"]["standard_exit_differs"]=True
        report_save(report)
        stage="search_after_faults"
        report["recovery_search"]={}
        for role,probes in report["search"].items():
            winner=next(r["engine"] for r in probes[:2] if r["ok"])
            query="FreeBSD" if winner=="wikipedia" else "FreeBSD documentation"
            result=profile_search(role,winner,query,report,"after_faults_"+winner)
            report["recovery_search"][role]=result
            require(result["ok"],role+" search did not recover after network faults")
        stage="standard"
        check_standard(cid,fingerprint)
        report["checks"]["standard_unchanged"]=True
        stage="enable"
        rt.call("systemctl","enable",SERVICE)
        report["status"]="local_ready_external_router_test_pending"
        report["completed_utc"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        report["not_verified"]=["external_router_tunnel_loss","packet_capture","reboot_docker_restart",
                                "future_gateway_auth_and_profile_binding","arbitrary_url_and_browser_ssrf",
                                "full_onion_coverage"]
        report_save(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 0
    except ERRORS as exc:
        report.update(status="failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,(base.GateError,rt.Gate)):
            report["reason"]=str(exc)
        if prepared:
            report["worker_state"]=rt.worker_diagnostics()
            if (rt.STATE/"last-runtime.json").is_file():
                report["runtime"]=safe_json(rt.STATE/"last-runtime.json")
            p=rt.call("systemctl","disable","--now",SERVICE,timeout=180,check=False)
            report["service_stopped"]=p.returncode==0
            try:
                rt.clean_start(v)
                require(not rt.OWNER.exists(),"runtime ownership marker remains")
                report["runtime_cleanup_verified"]=True
            except ERRORS:
                report["runtime_cleanup_verified"]=False
        try:
            check_standard(cid,fingerprint)
            report["standard_unchanged"]=True
        except ERRORS:
            report["standard_unchanged"]=False
        report_save(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 1

def verify():
    report=safe_json(RECEIPT)
    require(report.get("revision")==base.check_target() and report.get("status")=="local_ready_external_router_test_pending",
            "C004 receipt not accepted or revision differs")
    base.smoke.ready()
    print(json.dumps(report,sort_keys=True))
    return 0

def rollback():
    require(os.geteuid()==0,"operator sudo required")
    base.check_target()
    report=safe_json(RECEIPT)
    require(UNIT.is_file() and rt.STATE.is_dir(),"C004 managed state missing")
    rt.call("systemctl","disable","--now",SERVICE,timeout=180)
    require(not set(cfg.NS.values()).intersection(rt.namespaces()) and
            not any(rt.docker_id(n) for n in rt.NAMES.values()),"C004 runtime cleanup incomplete")
    require(rt.call("nft","list","table","inet",rt.HOST_TABLE,check=False).returncode!=0,"C004 firewall cleanup incomplete")
    v=cfg.validate(safe_json(rt.STATE/"runtime.json")["config"])
    rt.clean_start(v)
    require(not rt.OWNER.exists(),"runtime ownership marker remains")
    standard_state()
    report["status"]="rolled_back"
    report_save(report)
    print(json.dumps(report,sort_keys=True))
    return 0

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="action",required=True)
    a=sub.add_parser("apply")
    a.add_argument("--config",type=Path)
    sub.add_parser("retry")
    sub.add_parser("verify")
    sub.add_parser("rollback")
    args=parser.parse_args()
    os.umask(0o077)
    try:
        return {"apply":lambda:apply(args),"retry":lambda:apply(args,True),"verify":verify,"rollback":rollback}[args.action]()
    except ERRORS as exc:
        print("C004_FAILED",type(exc).__name__,str(exc) if isinstance(exc,(base.GateError,rt.Gate)) else "",flush=True)
        return 1

if __name__=="__main__":
    sys.exit(main())
