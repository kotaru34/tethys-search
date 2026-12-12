"""Private/Tor fetch admission for the pinned C005 operator.

The caller holds the C005 lock. A verified root-owned admission is passed
in process to the unchanged C005 broker/renderer implementation.
"""
from tethys_search.fetch_policy import FetchError,target
from .profile_search import validate_admission,seal_matches

def error(profile,status,code):
    return {"profile":profile,"status":status,"error":code}

def execute_fetch(c,row,admission):
    profile=row.get("profile") if isinstance(row,dict) else None
    if profile not in ("private","tor"):
        return error(profile,"invalid_request","invalid_profile")
    try:
        admission=validate_admission(admission)
    except (ValueError,TypeError):
        return error(profile,"blocked","profile_fetch_not_admitted")
    if profile not in admission.get("fetch_profiles",[]):
        return error(profile,"blocked","profile_fetch_not_admitted")
    if set(row)!={"operation","profile","url","mode","max_chars"} or row["operation"]!="profile_fetch_live":
        return error(profile,"invalid_request","invalid_request")
    try:
        job=c.validate_job({k:v for k,v in row.items() if k!="operation"})
    except (FetchError,ValueError,TypeError):
        return error(profile,"invalid_request","invalid_url")
    def admitted(role):
        return role==profile and seal_matches(c,admission)
    if not admitted(profile):
        return error(profile,"blocked","profile_runtime_unverified")
    result=c.job_run(job,admission=admitted)
    if not admitted(profile):
        return error(profile,"blocked","profile_runtime_unverified")
    if not isinstance(result,dict) or result.get("profile")!=profile:
        return error(profile,"unavailable","backend_profile_mismatch")
    if "url" in result:
        try:
            if target(result["url"],profile).onion!=target(job["url"],profile).onion:
                raise FetchError("onion_boundary")
        except (FetchError,ValueError,TypeError):
            return error(profile,"unavailable","onion_boundary")
    return result
