"""C006 trace.moe URL adapter contract; no direct network call.
Only a future trusted gateway can construct the consent/validation grant.
The C005 GET transport must remain the only network executor."""
from dataclasses import dataclass
import math
from urllib.parse import urlencode,urlsplit
from tethys_search.fetch_policy import target

@dataclass(frozen=True)
class PublicImageGrant:
    # Construct exclusively after ownership/consent + broker-side public
    # resolution and image validation. Not a user-supplied JSON object.
    profile:str
    image_url:str
    provider:str
    consent:bool
    validated_public:bool

def trace_request(grant):
    if type(grant) is not PublicImageGrant or grant.provider!="trace.moe" or grant.consent is not True or grant.validated_public is not True:
        raise ValueError("reverse_consent_or_validation_required")
    # Private/Tor URL disclosure to an external index is not supported.
    if grant.profile!="standard":
        raise ValueError("reverse_profile_not_admitted")
    t=target(grant.image_url,grant.profile)
    if t.scheme!="https" or t.onion or t.literal or urlsplit(t.url).query or len(t.url)>2048:
        raise ValueError("reverse_public_https_url_required")
    return {"provider":"trace.moe","profile":"standard","method":"GET",
            "url":"https://api.trace.moe/search?"+urlencode({"url":t.url,"anilistInfo":""}),
            "follow_redirects":False}

def trace_results(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get("result"),list) or payload.get("error"):
        raise ValueError("reverse_provider_error")
    matches=[]
    for row in payload["result"][:25]:
        if not isinstance(row,dict):
            continue
        sim=row.get("similarity")
        anime=row.get("anilist")
        ident=anime.get("id") if isinstance(anime,dict) else anime
        if type(sim) not in (int,float) or not math.isfinite(sim) or not 0<=sim<=1 or type(ident) is not int or ident<=0:
            continue
        title=anime.get("title",{}) if isinstance(anime,dict) else {}
        title=title if isinstance(title,dict) else {}
        name=next((title[k][:300] for k in ("english","romaji","native") if isinstance(title.get(k),str) and title[k]),"")
        episode=row.get("episode")
        if not isinstance(episode,(int,str)) or isinstance(episode,bool):
            episode=None
        if isinstance(episode,str):
            episode=episode[:32]
        times=[]
        for key in ("from","to"):
            val=row.get(key)
            times.append(round(val,3) if type(val) in (int,float) and math.isfinite(val) and 0<=val<=86400 else None)
        matches.append({"provider":"trace.moe","title":name,"anilist_id":ident,
                        "source_url":f"https://anilist.co/anime/{ident}","similarity":round(sim,5),
                        "episode":episode,"from_seconds":times[0],"to_seconds":times[1]})
    matches.sort(key=lambda x:(-x["similarity"],x["anilist_id"]))
    return {"status":"ok" if matches else "no_results","matches":matches[:10]}
