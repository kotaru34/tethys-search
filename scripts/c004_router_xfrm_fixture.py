#!/usr/bin/env python3
"""CI-only synthetic router policy regression. No real topology or Internet.

All links, nftables, routes, XFRM states and fault injection are in three
fresh namespaces. Public documentation addresses and disposable test keys.
Run only on a disposable Linux CI VM with root and XFRM support.
"""
import json
import os
import secrets
import subprocess as sp

CLIENT="192.0.2.2"
STANDARD="192.0.2.3"
GATEWAY="192.0.2.1"
OUTER_A="198.51.100.1"
OUTER_B="198.51.100.2"
TARGET="203.0.113.10"
MARK="0x1234"
TABLE="123"
IFID="42"
# Deliberately public synthetic key material; never usable in production.
KEY_A="0x"+"11"*16+"01020304"
KEY_B="0x"+"22"*16+"05060708"

def require(ok,code):
    if not ok:
        raise AssertionError(code)

def call(*args,check=True,data=None):
    r=sp.run(args,input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=15)
    if check and r.returncode:
        # Only synthetic CI data exists in these commands.
        raise RuntimeError(f"{args[0]} failed: {r.stderr.decode(errors='replace')[:1000]}")
    return r

def main():
    require(os.geteuid()==0,"root_ci_required")
    suffix=secrets.token_hex(4)
    c,r,p=("ts4audit-"+s+"-"+suffix for s in ("c","r","p"))
    created=[]
    checks={}
    def ip(ns,*args,check=True):
        return call("ip","-n",ns,*args,check=check)
    def run(ns,*args,check=True,data=None):
        return call("ip","netns","exec",ns,*args,check=check,data=data)
    def nft(ns,body):
        run(ns,"nft","-f","-",data=body.encode())
    def pair(a,an,b,bn):
        ip(a,"link","add",an,"type","veth","peer","name",bn,"netns",b)
        ip(a,"link","set",an,"up")
        ip(b,"link","set",bn,"up")
    def addr(ns,dev,address):
        ip(ns,"addr","add",address,"dev",dev)
    def ping(source):
        return run(c,"ping","-4","-n","-I",source,"-c","1","-W","2","-w","3",TARGET,check=False).returncode==0
    def packets(ns,table,chain,comment):
        row=json.loads(run(ns,"nft","-j","list","chain","ip",table,chain).stdout)
        matches=[e["rule"] for e in row["nftables"] if "rule" in e and e["rule"].get("comment")==comment]
        # nft JSON may attach comment to a rule or its expr, depending on version.
        if not matches:
            matches=[e["rule"] for e in row["nftables"] if "rule" in e
                     and any(x.get("comment")==comment for x in e["rule"]["expr"])]
        require(len(matches)==1,"counter_rule")
        counts=[e["counter"]["packets"] for e in matches[0]["expr"] if "counter" in e]
        require(len(counts)==1,"counter_value")
        return counts[0]
    def clear():
        return packets(p,"observe","ingress","clear")
    def esp():
        return packets(p,"observe","ingress","esp")
    def reject():
        return packets(r,"guard","forward","kill")
    def route(mark):
        row=json.loads(ip(r,"-j","-4","route","get",TARGET,"from",CLIENT,"iif","lan","mark",mark).stdout)
        require(len(row)==1,"route_schema")
        return row[0]["dev"]
    def state(ns,src,dst,spi,key):
        ip(ns,"xfrm","state","add","src",src,"dst",dst,"proto","esp","spi",spi,
           "mode","tunnel","if_id",IFID,"aead","rfc4106(gcm(aes))",key,"128")
    def policy(ns,direction,src,dst,outer_src,outer_dst):
        ip(ns,"xfrm","policy","add","dir",direction,"src",src+"/32","dst",dst+"/32",
           "if_id",IFID,"tmpl","src",outer_src,"dst",outer_dst,"proto","esp","mode","tunnel")
    def mark():
        nft(r,f"""table ip pbr {{
 chain ingress {{
  type filter hook prerouting priority mangle; policy accept;
  iifname "lan" ip saddr {CLIENT} meta mark set {MARK}
 }}
}}""")
    try:
        for ns in (c,r,p):
            call("ip","netns","add",ns)
            created.append(ns)
            ip(ns,"link","set","lo","up")
            run(ns,"sysctl","-qw","net.ipv4.conf.all.rp_filter=0","net.ipv4.conf.default.rp_filter=0")
        pair(c,"edge",r,"lan")
        pair(r,"wan",p,"underlay")
        addr(c,"edge",CLIENT+"/24")
        addr(c,"edge",STANDARD+"/24")
        addr(r,"lan",GATEWAY+"/24")
        addr(r,"wan",OUTER_A+"/30")
        addr(p,"underlay",OUTER_B+"/30")
        addr(p,"lo",TARGET+"/32")
        run(r,"sysctl","-qw","net.ipv4.ip_forward=1")
        for ns,dev in ((c,"edge"),(r,"lan"),(r,"wan"),(p,"underlay")):
            run(ns,"sysctl","-qw","net.ipv4.conf."+dev+".rp_filter=0")
        ip(c,"route","add","default","via",GATEWAY)
        ip(r,"route","add",TARGET+"/32","via",OUTER_B,"dev","wan")
        ip(p,"route","add",STANDARD+"/32","via",OUTER_A,"dev","underlay")
        for ns,dev in ((r,"wan"),(p,"underlay")):
            ip(ns,"link","add","secure","type","xfrm","dev",dev,"if_id",IFID)
            ip(ns,"link","set","secure","up")
            run(ns,"sysctl","-qw","net.ipv4.conf.secure.rp_filter=0")
        ip(r,"route","add","table",TABLE,OUTER_B+"/32","dev","wan")
        ip(r,"route","add","table",TABLE,"default","dev","secure")
        ip(r,"rule","add","priority","123","fwmark",MARK,"lookup",TABLE)
        ip(p,"route","add",CLIENT+"/32","dev","secure")
        mark()
        # Equivalent predicate and ordering, not a copy of live configuration.
        nft(r,f"""table ip guard {{
 chain forward {{
  type filter hook forward priority filter; policy accept;
  ip saddr {CLIENT} iifname "lan" oifname != "secure" counter reject comment "kill"
  ct state established,related accept
 }}
}}""")
        nft(p,f"""table ip observe {{
 chain ingress {{
  type filter hook prerouting priority raw; policy accept;
  iifname "underlay" ip daddr {TARGET} ip protocol icmp counter comment "clear"
  iifname "underlay" ip protocol esp counter comment "esp"
 }}
}}""")
        checks["ordinary_wan_positive_control"]=ping(STANDARD) and clear()>0
        require(checks["ordinary_wan_positive_control"],"capture_positive_control")
        for ns in (r,p):
            state(ns,OUTER_A,OUTER_B,"0x100",KEY_A)
            state(ns,OUTER_B,OUTER_A,"0x200",KEY_B)
        policy(r,"out",CLIENT,TARGET,OUTER_A,OUTER_B)
        policy(p,"in",CLIENT,TARGET,OUTER_A,OUTER_B)
        policy(p,"out",TARGET,CLIENT,OUTER_B,OUTER_A)
        policy(r,"in",TARGET,CLIENT,OUTER_B,OUTER_A)
        policy(r,"fwd",TARGET,CLIENT,OUTER_B,OUTER_A)
        before,encrypted=clear(),esp()
        checks["marked_route_secure"]=route(MARK)=="secure"
        checks["encrypted_roundtrip"]=ping(CLIENT) and esp()>encrypted and clear()==before
        require(checks["marked_route_secure"] and checks["encrypted_roundtrip"],"encrypted_positive_control")
        # Faults affect only the synthetic router namespace.
        ip(r,"xfrm","state","flush")
        before=clear()
        checks["missing_sa_no_cleartext"]=route(MARK)=="secure" and not ping(CLIENT) and clear()==before
        ip(r,"xfrm","policy","flush")
        before=clear()
        checks["missing_policy_no_cleartext"]=route(MARK)=="secure" and not ping(CLIENT) and clear()==before
        ip(r,"route","del","table",TABLE,"default","dev","secure")
        before,blocked=clear(),reject()
        checks["route_loss_falls_to_wan"]=route(MARK)=="wan"
        checks["route_loss_rejected"]=not ping(CLIENT) and reject()>blocked and clear()==before
        ip(r,"route","add","table",TABLE,"default","dev","secure")
        run(r,"nft","delete","table","ip","pbr")
        before,blocked=clear(),reject()
        checks["mark_loss_route_wan"]=route("0")=="wan"
        checks["mark_loss_rejected"]=not ping(CLIENT) and reject()>blocked and clear()==before
        before=clear()
        checks["standard_still_works"]=ping(STANDARD) and clear()>before
        require(all(checks.values()),"synthetic_fail_closed_gate")
    finally:
        for ns in reversed(created):
            call("ip","netns","del",ns)
    checks["namespaces_removed"]=all(call("ip","netns","exec",ns,"true",check=False).returncode!=0 for ns in created)
    require(checks["namespaces_removed"],"namespace_cleanup")
    print(json.dumps({"checkpoint":"C004RouterXfrmFixture","status":"passed","checks":checks,
                      "scope":"synthetic_linux_kernel_not_live_router_outage","real_router_changed":False},sort_keys=True))

if __name__=="__main__":
    main()
