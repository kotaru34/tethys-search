#!/usr/bin/env python3
"""Root-only search operator in the unified production checkout."""
import base64
import contextlib
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess as sp
import sys
import urllib.parse

ROOT=Path("/opt/tethys-search")
C005_LIB=Path("/usr/local/lib/tethys-search-c005")
MAX_IN=12*1024*1024
MAX_REPLY=6*1024*1024
c=None

def ensure_visual_cache(profile, cache_path, uid=None):
    """Create the account's own cache path, and refuse a path that belongs to someone else.

    A shared root is not a profile path; a directory owned by another account is not this job's
    write path, and that is what raised the permission error inside the browser launch. The uid is
    taken from the operator's own account state when it is available, and passed by the caller when
    it is not, so the ownership check is the same check either way.

    A root-owned path is refused for the job, because creating a directory under a root-owned parent
    is a write the job cannot perform.
    """
    from tethys_search.fetch_policy import PROFILES
    if profile not in PROFILES:
        raise RuntimeError("profile_scope")
    path = Path(cache_path)
    if path != Path(VISUAL_CACHE) / profile:
        raise RuntimeError("visual_cache_scope")
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise RuntimeError("visual_cache_not_writable")
    expected = uid if uid is not None else c.account_state()[profile]["uid"]
    require(path.stat().st_uid == expected, "visual_cache_owner_mismatch")
    return str(path)


def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def trusted(path,directory):
    s=path.lstat()
    require(s.st_uid==0 and not s.st_mode&0o022 and
            (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode)),"untrusted_checkout")

def preflight():
    global c
    require(os.geteuid()==0 and Path(__file__).resolve()==ROOT/"scripts/c006_c007.py","operator_checkout_required")
    for p in (ROOT,ROOT/".git",ROOT/"scripts",ROOT/"src"):
        trusted(p,True)
    for p in (ROOT/"src/tethys_evidence",ROOT/"src/tethys_quality"):
        trusted(p,True)
        for f in p.glob("*.py"):
            trusted(f,False)
    sys.path.insert(0,str(ROOT/"scripts"))
    sys.path.insert(0,str(ROOT/"src"))
    import c005
    c=c005
    c.accepted_runtime(c.installed())
    c.c004_state()

VISUAL_CACHE="/var/lib/tethys-search-c005-cache"
VISUAL_RUN="tethys-c006-visual"


def visual_account(profile):
    """The paths belong to the account that runs the job, not to whoever created them. A shared
    cache root was refused for a write the browser performs itself, so each profile has its own
    path under the service cache root. The segment is the profile itself; nothing is invented and
    no other profile's path is used."""
    from tethys_search.fetch_policy import PROFILES
    if profile not in PROFILES:
        raise RuntimeError("profile_scope")
    return {"home": "/run/" + VISUAL_RUN, "cache": VISUAL_CACHE + "/" + profile}


def unit(unit,props,python,module,row,timeout):
    env=str(ROOT/"src")
    args=["systemd-run","--quiet","--collect","--wait","--pipe","--service-type=exec",
          "--unit="+unit,"--setenv=PYTHONPATH="+env,"--setenv=PYTHONDONTWRITEBYTECODE=1",
          "--setenv=PYTHONUNBUFFERED=1","--setenv=LANG=C.UTF-8"]
    # The browser looks up its build and its model through the account's own cache path, so the
    # unit names a cache the account owns. A cache belonging to another account is not this path.
    # The account needs a home it owns, because the browser creates its profile directory there:
    # that is the unit's runtime directory. The build and the model are read through the shared
    # copy, which is read-only for the job. Only the visual shape changes the unit's shape; a
    # plain path keeps the existing no-route, broker-served form.
    if visual:
        # Imported here, not at the top: the operator runs with -I, which ignores PYTHONPATH, so
        # the source tree is only reachable after the paths this module inserts.
        from tethys_search import fetch_browser as fb
        # The profile is read from the request the operator was given, not defaulted. A wrapped
        # row carries the request inside it, and a direct row is the request itself; both forms
        # are the same ones visual_job_shape reads.
        request = row.get("request") if isinstance(row, dict) else None
        request = request if isinstance(request, dict) else row
        profile = request.get("profile")
        paths = fb.job_runtime_paths(profile, visual_account(profile)["home"],
                                    visual_account(profile)["cache"])
        # The path has to exist and belong to that account before the job starts; a directory
        # created by another account is not the job's own path, and the browser's first write
        # there is what failed with a permission error.
        ensure_visual_cache(profile, paths["XDG_CACHE_HOME"])
        args += ["--property=RuntimeDirectory=" + VISUAL_RUN,
                 "--property=RuntimeDirectoryMode=0700",
                 "--setenv=HOME=" + paths["HOME"],
                 "--setenv=XDG_CACHE_HOME=" + paths["XDG_CACHE_HOME"]]
        props += ["RuntimeDirectory=" + VISUAL_RUN, "RuntimeDirectoryMode=0700"]
        args += ["--setenv=HOME=" + paths["HOME"], "--setenv=XDG_CACHE_HOME=" + paths["XDG_CACHE_HOME"]]
    args+=["--property="+p for p in props]
    args += [str(python),"-m",module]
    p=sp.run(args,input=json.dumps(row,ensure_ascii=True,separators=(",",":")).encode(),
             stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    require(p.returncode==0 and 0<len(p.stdout)<=MAX_REPLY,"worker_runtime_failed")
    value=json.loads(p.stdout)
    require(isinstance(value,dict) and isinstance(value.get("status"),str),"worker_schema")
    return value

def common():
    # Keep C005 hardening; additionally block local search and runtime control
    # paths from offline parsers. Dynamic UID gets no supplementary broker group.
    return [p for p in c.COMMON if not p.startswith("InaccessiblePaths=")]+[
        "StandardError=null","RestrictAddressFamilies=AF_UNIX AF_INET AF_NETLINK",
        "InaccessiblePaths=-/run/dbus -/run/systemd/resolve -/run/nscd -/run/docker.sock -/run/user -/run/netns -/run/tethys-c005-control -/etc/tethys-search -/var/lib/tethys-search"]

def offline(row):
    require(c.mem_available()>=700,"memory_headroom")
    name="tethys-c006-offline-"+secrets.token_hex(8)+".service"
    props=common()+["DynamicUser=yes","PrivateNetwork=yes","MemoryMax=384M","TasksMax=24",
                    "CPUQuota=100%","RuntimeMaxSec=25","TimeoutStopSec=5"]
    try:
        return unit(name,props,"/usr/bin/python3","tethys_evidence.worker",row,40)
    finally:
        c.stop_unit(name)

def network(row):
    # Reuse the proven Standard UID guard and C005 global lock, but not its
    # generic GET broker. The one-shot executor knows only two fixed POST URLs.
    v,cid,fingerprint=c.c004_state()
    require(c.mem_available()>=700 and not c.guard_exists(),"network_preflight")
    a=c.account_state()["standard"]
    uid=a["uid"]
    require(not c.account_processes(uid),"standard_uid_busy")
    extra=tuple(ipaddress.collapse_addresses((*[ipaddress.IPv4Network(x) for x in v["blocked_public"]],
                    ipaddress.IPv4Interface(v["address"]).network)))
    dns=v["dns"]
    name="tethys-c006-upload-"+secrets.token_hex(8)+".service"
    guard=False
    visual = c.visual_job_shape(row)
    try:
        # The same decision function as the C005 job, so the rules a visual unit gets and the
        # rules a job gets cannot disagree.
        c.add_guard_for(row, uid, c.standard_route(dns), dns, extra)
        guard=True
        props=common()+["User="+c.ACCOUNT["standard"],"Group="+c.ACCOUNT["standard"],
                        "MemoryMax=128M","TasksMax=16","CPUQuota=100%","RuntimeMaxSec=50",
                        "TimeoutStopSec=5"]
        request={"request":row,"dns":dns,"extra":[str(n) for n in extra]}
        if visual:
            # The browser looks up its build and its model through the account's own cache. A
            # cache belonging to another account is not this path.
            request["cache_home"]=VISUAL_CACHE
        return unit(name,props,C005_LIB/"venv/bin/python","tethys_evidence.upload",request,65)
    finally:
        c.stop_unit(name)
        require(not c.account_processes(uid),"upload_process_remains_guard_retained")
        if guard:
            c.call("nft","delete","table","inet",c.TABLE)
        require(not c.guard_exists(),"stale_guard_review")
        require(c.base.inspect_core()==cid and c.base.fingerprint()==fingerprint,"standard_core_changed")

def profile_visual_network(row,profile,admission):
    from tethys_quality.profile_visual_runtime import network as scoped_network
    return scoped_network(c,row,profile,admission,unit,common,C005_LIB/"venv/bin/python")

def reverse(row,*,network_call=None):
    profile=row.get("profile")
    scoped=network_call is not None
    if network_call is None:
        network_call=network
    common_fields={"operation","profile","provider","consent","api_key"}
    require(set(row) in (common_fields|{"data_b64"},common_fields|{"url"}) and
            (profile=="standard" and not scoped or profile in ("private","tor") and scoped) and row["provider"] in (("trace.moe",) if scoped else ("trace.moe","tineye")) and
            row["consent"] is True,"explicit_standard_provider_consent_required")
    # Operator policy: no paid external API or personal credentials.
    # The paid TinEye codec remains available only for offline fixture tests.
    from tethys_evidence.provider_policy import require_live_upload
    require_live_upload(row["provider"],row["api_key"])
    if "url" in row:
        fetched=network_call({"operation":"fetch_public_image","url":row["url"]})
        if fetched.get("status")!="ok":
            return fetched|{"stage":"image_acquisition"}
        data=fetched["data_b64"]
    else:
        data=row["data_b64"]
    image=offline({"operation":"sanitize_image","data_b64":data})
    if image.get("status")!="ok":
        return image|{"stage":"image_normalization"}
    return network_call({"provider":row["provider"],"profile":profile,"consent":True,
                    "image_b64":image["data_b64"],"sha256":image["sha256"],"api_key":row["api_key"]})|{"stage":"visual_providers","provider":row["provider"]}

def visual_search(row,*,network_call=None):
    profile=row.get("profile")
    scoped=network_call is not None
    if network_call is None:
        network_call=network
    # Explicit destinations and consent for every provider; no implicit upload.
    required={"operation","profile","providers","consent","mode"}
    require(required<=set(row) and set(row)<=required|{"data_b64","url","fixture","hint","max_results","crop"}
            and sum(k in row for k in ("data_b64","url","fixture"))==1 and (profile=="standard" and not scoped or profile in ("private","tor") and scoped and "fixture" not in row)
            and row["consent"] is True,"explicit_standard_provider_consent_required")
    providers=row["providers"]
    mode=row["mode"]
    hint=row.get("hint","")
    count=row.get("max_results",10)
    require(isinstance(providers,list) and 1<=len(providers)<=2 and
            all(isinstance(p,str) and p in (("iqdb",) if scoped else ("bing_visual","google_lens","iqdb")) for p in providers)
            and len(set(providers))==len(providers) and mode in ("duplicate","visual_similarity","product")
            and isinstance(hint,str) and len(hint)<=500 and type(count) is int and 1<=count<=20,"visual_limits")
    require(not scoped or len(providers)==1,"visual_limits")
    # IQDB: one consent-scoped image, broker-validated public HTTPS URL,
    # or approved public fixture. No direct provider URL disclosure.
    if "iqdb" in providers:
        require(providers==["iqdb"] and ("data_b64" in row or "url" in row or row.get("fixture") in ("trace_public","iqdb_demo_public")) and mode=="visual_similarity",
                "iqdb_public_fixture_only")
    acquisition=[]
    if "fixture" in row:
        require(row["fixture"] in ("nalgene_public","trace_public","iqdb_demo_public"),"invalid_visual_fixture")
        # Same licensed photograph, two independent public source locations.
        # Only input retrieval may fall back. Each visual provider gets at
        # most one upload, and only after offline normalization succeeds.
        locations=(
            ("wikimedia","https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg"),
            ("flickr_original","https://live.staticflickr.com/65535/49126638208_54b49566d0_o.jpg"),
        )
        if row["fixture"]=="trace_public":
            require(providers==["iqdb"],"iqdb_public_fixture_only")
            locations=(("existing_public_trace_fixture","https://images.plurk.com/32B15UXxymfSMwKGTObY5e.jpg"),)
        if row["fixture"]=="iqdb_demo_public":
            require(providers==["iqdb"],"iqdb_public_fixture_only")
            locations=(("upstream_iqdb_demo","https://raw.githubusercontent.com/kitUIN/PicImageSearch/784713e546273a09aae4b247a8b6f798825efafa/demo/images/test01.jpg"),)
        for name,url in locations:
            fetched=network_call({"operation":"fetch_public_image","url":url})
            acquisition.append({"source":name,**{k:fetched[k] for k in ("status","error","http_status","mime","bytes") if k in fetched}})
            if fetched.get("status")=="ok":
                break
        else:
            return {"status":"unavailable","error":"visual_fixture_unavailable","acquisition":acquisition,"providers":[]}
        data=fetched["data_b64"]
    elif "url" in row:
        fetched=network_call({"operation":"fetch_public_image","url":row["url"]})
        if fetched.get("status")!="ok":
            return fetched|{"stage":"image_acquisition"}
        data=fetched["data_b64"]
    else:
        data=row["data_b64"]
    image=offline({"operation":"sanitize_image","data_b64":data,"crop":row.get("crop")})
    if image.get("status")!="ok":
        return image|{"stage":"image_normalization","acquisition":acquisition}
    results=[]
    for provider in providers:
        result=network_call({"operation":"visual_upload","provider":provider,"profile":profile,"consent":True,
                        "image_b64":image["data_b64"],"sha256":image["sha256"],"mode":mode})
        # Errors contain only bounded internal codes; don't expose response tokens.
        results.append(result|{"provider":provider})
    merged=offline({"operation":"merge_visual","results":results,"mode":mode,"hint":hint,"max_results":count})
    return merged|{"acquisition":acquisition,"stage":"visual_providers"}

def search_live(row):
    from tethys_quality.api import execute
    from tethys_quality.policy import installed_video_pool,installed_extended_pool,EXTENDED_POOLS
    video_engines=None
    category=row.get("category")
    if category=="video" or category in EXTENDED_POOLS:
        cfg=json.loads((c.base.STATE/"core-config/settings.yml").read_bytes())
        if category=="video":
            video_engines=installed_video_pool(cfg)
        else:
            try:
                installed_extended_pool(cfg,category)
            except ValueError:
                return {"status":"unsupported","profile":"standard","error":"extended_settings_not_admitted"}
    return execute(c.base.smoke.request,dict(row,operation="search"),video_engines=video_engines)

def lookup_live(row):
    if "category" in row:
        from tethys_quality.api import execute
        return execute(c.base.smoke.request,dict(row,operation="quick_lookup"),
                       fetch_document=lambda url:c.job_run({"url":url,"profile":"standard","mode":"documentation","max_chars":16000}))
    require(set(row)<={"operation","profile","query","max_chars","fetch_top","category","max_results"} and
            row.get("profile")=="standard","standard_only")
    q=row.get("query")
    size=row.get("max_chars",2400)
    fetch_top=row.get("fetch_top",0)
    require(isinstance(q,str) and 1<=len(q)<=500 and type(size) is int and 300<=size<=6000 and
            type(fetch_top) is int and 0<=fetch_top<=2,"lookup_limits")
    # Existing C002 loopback endpoint only; no extra listener, direct egress
    # or untrusted engine/category selector. C002 smoke opener rejects redirects.
    if "category" in row:
        from tethys_evidence.search_policy import search_fields,normalize_search
        category=row["category"]
        require(category in ("standard","wiki","git","tech"),"invalid_category")
        fields=search_fields(q,category)
        limit=row.get("max_results",12)
        require(type(limit) is int and 1<=limit<=20,"invalid_limit")
    else:
        fields={"q":q,"format":"json"}
        limit=12
    code,mime,raw=c.base.smoke.request("/search",fields,timeout=25)
    require(code==200 and mime=="application/json","search_response")
    payload=json.loads(raw)
    require(isinstance(payload,dict) and isinstance(payload.get("results"),list),"search_schema")
    from tethys_search.fetch_policy import target,FetchError
    from tethys_evidence.lookup_ingest import ingest
    if "category" in row:
        sources,fetch_targets,diagnostics=ingest(payload,category,q,limit)
    else:
        # Legacy operator smoke retains its original search parameters.
        sources=[]
        seen=set()
        for hit in payload["results"][:100]:
            if not isinstance(hit,dict):
                continue
            try:
                url=target(hit.get("url"),"standard").url
            except (FetchError,ValueError,TypeError):
                continue
            title=hit.get("title")
            snippet=hit.get("content")
            if url in seen or len(url)>4096 or not isinstance(title,str) or not isinstance(snippet,str):
                continue
            seen.add(url)
            sources.append({"profile":"standard","url":url,"title":title[:500],
                            "text":snippet[:4000],"kind":"snippet"})
            if len(sources)>=12:
                break
        fetch_targets=list(sources)
        errors=payload.get("unresponsive_engines")
        diagnostics={"search_sources":len(seen),"snippet_sources":len(sources),"structured_sources":0,
                     "unresponsive_engines":len(errors) if isinstance(errors,list) else None}
    fetch_count=0
    for hit in fetch_targets[:fetch_top]:
        result=c.job_run({"url":hit["url"],"profile":"standard","mode":"documentation","max_chars":16000})
        if result.get("status")!="ok" or result.get("profile")!="standard":
            continue
        text=result.get("markdown")
        url=result.get("url")
        if not isinstance(text,str) or not text or not isinstance(url,str):
            continue
        sources.append({"profile":"standard","url":url,"title":str(result.get("title") or hit["title"])[:500],
                        "text":text[:16000],"kind":"document"})
        fetch_count+=1
    result=offline({"operation":"quick_lookup","profile":"standard","query":q,
                    "max_chars":size,"sources":sources})
    return result|diagnostics|{"fetched_documents":fetch_count,
                               "structured_provenance":"searxng_entity_reference_not_independent_fetch"}

def tineye_public_probe(row):
    # Fixed public fixture only. No user image, no arbitrary URL, no logging
    # or config change on our side. Existing SearXNG engine may be disabled
    # or upstream may reject requests; no fallback or fake success.
    require(set(row)=={"operation"},"invalid_request")
    code,mime,raw=c.base.smoke.request("/search",{
        "q":"https://tineye.com/images/meloncat.jpg","engines":"tineye","format":"json"},timeout=25)
    require(code==200 and mime=="application/json","search_response")
    payload=json.loads(raw)
    require(isinstance(payload,dict) and isinstance(payload.get("results"),list),"search_schema")
    from tethys_evidence.provider_status import searx_reverse_status
    return searx_reverse_status(payload)


def thumbnail_live(row):
    # This operation is internal to the trusted broker, not a model API.
    # Both transient workers run under the existing accepted C005 lock.
    require(set(row)=={"operation","profile","url"} and row["profile"]=="standard","invalid_request")
    from tethys_evidence.thumbnail import render_thumbnail_url
    result=render_thumbnail_url(row["url"],network,offline)
    if result.get("status")!="ok":
        return result
    jpeg=result.pop("data")
    return result|{"data_b64":base64.b64encode(jpeg).decode("ascii")}

def image_preview_live(row,*,network_call=None):
    from tethys_evidence.gateway_contract import public_image_url
    profile=row["profile"]
    require(set(row)=={"operation","profile","url"} and public_image_url(row["url"])==row["url"]
            and (profile=="standard" if network_call is None else profile in ("private","tor")),"invalid_request")
    fetched=(network_call or network)({"operation":"fetch_public_image","url":row["url"]})
    if fetched.get("status")!="ok":
        return fetched|{"profile":profile}
    preview=offline({"operation":"preview_raster","data_b64":fetched["data_b64"]})
    if preview.get("status")!="ok":
        return preview|{"profile":profile}
    return {"status":"ok","profile":profile,"mime":fetched["mime"],"data_b64":fetched["data_b64"],
            "preview_b64":preview["data_b64"]}

def live_admission(profile,scope):
    from tethys_evidence.gateway_service import load_config
    from tethys_quality.profile_search import bind_admission,ProfileRuntimeError
    configured=load_config().get("profile_search",{})
    if profile not in configured.get(scope,()):
        code={"profiles":"profile_not_admitted","fetch_profiles":"profile_fetch_not_admitted",
              "visual_profiles":"profile_visual_not_admitted"}[scope]
        return None,{"status":"blocked","profile":profile,"error":code}
    try:
        return bind_admission(c,configured),None
    except ProfileRuntimeError as exc:
        return None,{"status":"blocked","profile":profile,"error":exc.code}

def run_locked(row):
    # C005's exact pinned lock is nonblocking. Distinguish a refusal before
    # acquisition from any exception after entering the protected section.
    # No extra lock, no unlock or fault-marker changes.
    entered=False
    try:
        with c.lock():
            entered=True
            # Recheck the accepted runtime under the same lock used by C005.
            preflight()
            op=row.get("operation")
            if op in ("sanitize_image","pdf_text","quick_lookup"):
                result=offline(row)
            elif op=="thumbnail_live":
                result=thumbnail_live(row)
            elif op in ("reverse_image","visual_search","image_preview_live"):
                fn={"reverse_image":reverse,"visual_search":visual_search,"image_preview_live":image_preview_live}[op]
                role=row.get("profile")
                if role=="standard":
                    result=fn(row)
                else:
                    from tethys_evidence.gateway_backend import validate_backend
                    from tethys_quality.profile_search import seal_matches
                    admission,failure=live_admission(role,"visual_profiles")
                    if failure:
                        result=failure
                    else:
                        validate_backend(row,profile_visual=tuple(admission["visual_profiles"]))
                        result=fn(row,network_call=lambda request:profile_visual_network(request,role,admission))
                        if not seal_matches(c,admission):
                            result={"status":"blocked","profile":role,"error":"profile_runtime_unverified"}
                        else:
                            result=dict(result,profile=role)
            elif op=="quick_lookup_live":
                result=lookup_live(row)
            elif op in ("profile_search_live","profile_lookup_live"):
                from tethys_quality.profile_search import execute,execute_lookup,root_request,seal_matches
                requested=row.get("profile")
                admission,failure=live_admission(requested,"profiles")
                if failure:
                    result=failure
                else:
                    def guarded(profile,params):
                        response=root_request(c,profile,params)
                        if not seal_matches(c,admission):
                            raise ValueError("profile_runtime_unverified")
                        return response
                    lookup=op=="profile_lookup_live"
                    if lookup:
                        from tethys_quality.profile_fetch import execute_fetch
                        def fetch_document(role,url):
                            return execute_fetch(c,{"operation":"profile_fetch_live","profile":role,"url":url,"mode":"documentation","max_chars":16000},admission)
                        can_fetch=requested in admission.get("fetch_profiles",[])
                        result=execute_lookup(dict(row,operation="quick_lookup"),guarded,admitted=tuple(admission["profiles"]),fetch_document=fetch_document if can_fetch else None)
                    else:
                        result=execute(dict(row,operation="search"),guarded,admitted=tuple(admission["profiles"]))
                    if not seal_matches(c,admission):
                        result={"status":"blocked","profile":requested,"error":"profile_runtime_unverified"}
            elif op=="search_live":
                result=search_live(row)
            elif op=="profile_fetch_live":
                from tethys_quality.profile_fetch import execute_fetch
                admission,failure=live_admission(row.get("profile"),"fetch_profiles")
                result=failure if failure else execute_fetch(c,row,admission)
            elif op=="fetch_live":
                require(set(row)=={"operation","profile","url","mode","max_chars"} and row["profile"]=="standard","invalid_request")
                result=c.job_run({k:v for k,v in row.items() if k!="operation"})
            elif op=="tineye_public_probe":
                result=tineye_public_probe(row)
            else:
                raise RuntimeError("invalid_operation")
        return result
    except c.base.GateError as exc:
        if not entered and str(exc)=="C005 job already running":
            return {"status":"rate_limited","error":"c005_busy"}
        raise

def main():
    os.umask(0o077)
    try:
        preflight()
        raw=sys.stdin.buffer.read(MAX_IN+1)
        require(len(raw)<=MAX_IN,"request_budget")
        row=json.loads(raw)
        require(isinstance(row,dict),"invalid_request")
        result=run_locked(row)
        print(json.dumps(result,ensure_ascii=True,separators=(",",":")),flush=True)
        return 0 if result.get("status") in ("ok","no_results","insufficient") else 1
    except Exception as exc:
        # Fixed operator error codes only, not tracebacks/URLs/credentials.
        safe={"operator_checkout_required","untrusted_checkout","checkout_dirty","c005_checkout_revision",
              "c005_base_changed","c005_object_missing","unexpected_candidate_file","c005_receipt_not_accepted","memory_headroom",
              "worker_runtime_failed","worker_schema","network_preflight","standard_uid_busy",
              "upload_process_remains_guard_retained","stale_guard_review","standard_core_changed","profile_upload_cleanup_failed","profile_runtime_unverified","profile_visual_not_admitted","visual_namespace_mismatch","profile_uid_busy","stale_profile_job",
              "explicit_standard_provider_consent_required","provider_key_required","paid_provider_disabled","provider_credentials_disabled","standard_only",
              "visual_limits","invalid_visual_fixture","lookup_limits","invalid_category","invalid_query","invalid_limit","invalid_market","search_response","search_schema","request_budget","invalid_request","invalid_operation"}
        code=str(exc)
        print(json.dumps({"status":"unavailable","error":code if code in safe else "operator_failed",
                          "error_type":type(exc).__name__}),flush=True)
        return 1

if __name__=="__main__":
    sys.exit(main())

