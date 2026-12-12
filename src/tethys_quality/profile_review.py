"""Pure C004 live review helpers; no profile admission or router mutation."""
import hashlib
import json
from .profile_acceptance import assess_sequence

TABLES={"host":("inet","tethys_c004",{"input":"accept","output":"accept","forward":"accept"}),
        "private":("inet","tethys_worker",{"input":"drop","output":"drop","forward":"drop"}),
        "tor":("inet","tethys_worker",{"input":"drop","output":"drop","forward":"drop"}),
        "uplink":("inet","tethys_transport",{"input":"drop","output":"drop","forward":"drop"}),
        "nat":("ip","tethys_nat",{"postrouting":"accept"})}

def _stable(value):
    if isinstance(value,list):
        return [_stable(x) for x in value]
    if isinstance(value,dict):
        out={}
        for k,v in value.items():
            if k in ("handle","index"):
                continue
            if k=="counter" and isinstance(v,dict):
                v={name:val for name,val in v.items() if name not in ("packets","bytes")}
            out[k]=_stable(v)
        return out
    return value

def nft_inventory(row,role):
    family,name,policies=TABLES[role]
    entries=row.get("nftables") if isinstance(row,dict) else None
    if not isinstance(entries,list) or not entries or any(not isinstance(x,dict) for x in entries):
        raise ValueError("nft_schema")
    entries=[x for x in entries if "metainfo" not in x]
    tables=[x["table"] for x in entries if "table" in x]
    chains=[x["chain"] for x in entries if "chain" in x]
    rules=[x["rule"] for x in entries if "rule" in x]
    if (len(tables)!=1 or tables[0].get("family")!=family or tables[0].get("name")!=name
            or len(chains)!=len(policies) or {x.get("name"):x.get("policy") for x in chains}!=policies
            or any(x.get("hook")!=x.get("name") for x in chains)
            or any(x.get("family")!=family or x.get("table")!=name for x in chains+rules)
            or not rules or any(not isinstance(x.get("expr"),list) or not x["expr"] for x in rules)):
        raise ValueError("nft_inventory")
    # Forward-drop chains may intentionally contain zero rules.
    if not {"input","output"}<=set(x["chain"] for x in rules) and role!="nat":
        raise ValueError("nft_inventory")
    return _stable(entries)

def fingerprint(rows):
    if set(rows)!=set(TABLES):
        raise ValueError("nft_inventory")
    normalized={role:nft_inventory(row,role) for role,row in rows.items()}
    return hashlib.sha256(json.dumps(normalized,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def default_matches(rows,gateway,device):
    return (isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict)
            and rows[0].get("dst")=="default" and rows[0].get("gateway")==gateway
            and rows[0].get("dev")==device)

def search_summary(row):
    if not isinstance(row,dict) or not isinstance(row.get("results"),list):
        return {"status":"invalid_response","results":0,"attributed":0}
    results=row["results"]
    attributed=sum(isinstance(x,dict) and (x.get("engine")=="wikipedia" or
        isinstance(x.get("engines"),list) and "wikipedia" in x["engines"]) for x in results)
    return {"status":"observed" if attributed else "no_attributed_results",
            "results":len(results),"attributed":attributed}

def onion_summary(returncode,status,body):
    # No redirect following. 3xx establishes a response, not page retrieval.
    if type(returncode) is not int or type(status) is not int:
        return "probe_unavailable"
    if returncode==0 and status==200 and body and b"tor project" in body.lower():
        return "page_observed"
    if returncode==0 and 300<=status<400:
        return "redirect_observed"
    if 400<=status<600:
        return "http_error_received"
    return "probe_unavailable"

def classify(phases,checks,external_requested):
    if not checks or not all(v is True for v in checks.values()) or not phases or not phases[0].get("passed"):
        return "profile_review_incomplete"
    result=assess_sequence(phases)
    if external_requested:
        return ("external_observation_ready_packet_evidence_pending"
                if result["status"]=="observations_match_packet_evidence_pending"
                else "external_observation_incomplete")
    return "profile_baseline_observed_external_gates_pending" if len(phases)==1 else "profile_review_incomplete"


def _inventory_output(proc):
    if proc.returncode!=0 or not 1<=len(proc.stdout)<=4*1024*1024:
        raise ValueError("probe_output")
    return json.loads(proc.stdout)

def inventory(c,v):
    rt,cfg=c.c4rt,c.c4cfg
    checks={}
    for role,ns in cfg.NS.items():
        links=_inventory_output(rt.call("ip","-n",ns,"-j","link","show"))
        expect={"lo","host","transit"} if role in cfg.HOST else {"lo",v["nic"],cfg.TRANSIT["private"][0],cfg.TRANSIT["tor"][0]}
        checks[role+"_interfaces"]={x["ifname"] for x in links}==expect and len(links)==len(expect)
        ipv6=_inventory_output(rt.call("ip","-n",ns,"-j","-6","addr","show"))
        checks[role+"_ipv6_absent"]=isinstance(ipv6,list) and not any(x.get("addr_info") for x in ipv6)
    for role in cfg.HOST:
        checks[role+"_docker_none"]=rt.out("docker","inspect","--format","{{.HostConfig.NetworkMode}}",rt.NAMES[role])=="none"
    def defaults(role):
        return _inventory_output(rt.call("ip","-n",cfg.NS[role],"-j","-4","route","show","default"))
    checks["private_default_transit"]=default_matches(defaults("private"),cfg.TRANSIT["private"][1],"transit")
    checks["uplink_default_dedicated"]=default_matches(defaults("uplink"),v["gateway"],v["nic"])
    checks["tor_no_default"]=defaults("tor")==[]
    # A missing route lookup alone is insufficient; the inventory above
    # must also be present and valid. No actual direct traffic generated.
    checks["tor_no_direct_dns_route"]=rt.call("ip","-n",cfg.NS["tor"],"-4","route","get",v["dns"],check=False).returncode!=0
    checks["tor_no_direct_internet_route"]=rt.call("ip","-n",cfg.NS["tor"],"-4","route","get","1.1.1.1",check=False).returncode!=0
    tables={}
    for role,(family,name,_) in TABLES.items():
        args=("nft","-j","list","table",family,name)
        proc=rt.call(*args) if role=="host" else rt.nex(cfg.NS["uplink" if role=="nat" else role],*args)
        tables[role]=_inventory_output(proc)
    digest=fingerprint(tables)
    checks["scoped_nft_inventory"]=True
    return checks,digest

