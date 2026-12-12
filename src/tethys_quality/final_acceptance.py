"""Pure C009 evidence classification. Missing evidence is never a pass."""
from collections.abc import Mapping

MIB = 1024 * 1024
MIN_START_MIB = 1024
MIN_RUN_MIB = 512
MAX_LATENCY_MS = 30000
MIGRATION_KEYS = frozenset(("accepted_baseline","family_anonymous_denied",
    "family_cross_origin_denied","local_isolation","lookup_cache","lookup_fields",
    "model_cannot_grant_url","native_proxy_paths_denied","remote_isolation",
    "revision_only_transition","tls_acceptance","unchanged_runtime",
    "unsafe_url_denied","url_grant","url_grant_cross_chat_denied"))
# lookup_cache is conditional in the migration implementation. An accepted
# receipt must still have the actual cache check for this particular release.
COMPARISON_KEYS = frozenset(("bounded_observed_latency","mercury_ambiguity_observed",
    "mercury_ambiguity_preserved","no_numeric_regression",
    "no_observed_target_regression","reference_targets"))
TLS_KEYS = frozenset(("consent_action_denied","consent_not_model","family_auth_preserved",
    "legacy_search_preserved","model_action_denied","model_not_consent","model_not_legacy",
    "pdf_cross_chat_denied","pdf_removed","pdf_roundtrip","private_denied",
    "search_transport","tor_denied","unauthenticated_denied"))
# Explicitly distinguish the accepted Standard product from unfinished full
# profile/provider acceptance. These keys cannot be satisfied by this runner.
REMAINING = ("authenticated_family_browser","registered_native_client_attachment",
    "sustained_load_and_rate_budget","external_tunnel_loss_and_packet_observation",
    "reboot_docker_lifecycle","onion_and_private_tor_gateway_admission",
    "independent_backup_restore","visual_provider_quality","provider_availability")

def all_true(row, required):
    return isinstance(row, Mapping) and required <= set(row) and all(v is True for v in row.values())

def receipt_checks(row, revision):
    if not isinstance(row, Mapping):
        return {"receipt_pin":False,"migration_checks":False,"comparison_checks":False,
                "tls_checks":False,"ocr":False}
    comp = row.get("comparison")
    ocr = row.get("operator_ocr")
    return {
        "receipt_pin": row.get("revision")==revision and row.get("status")=="quality_runtime_ready",
        "migration_checks": all_true(row.get("checks"), MIGRATION_KEYS),
        "comparison_checks": all_true(comp.get("checks") if isinstance(comp,Mapping) else None, COMPARISON_KEYS),
        "tls_checks": all_true(row.get("tls_checks"), TLS_KEYS),
        "ocr": isinstance(ocr,Mapping) and ocr.get("status")=="ok" and ocr.get("ocr_status")=="complete"
               and ocr.get("ocr_performed") is True and ocr.get("ocr_pages")==[1]
               and ocr.get("ocr_pending_pages")==[],
    }

def mem_available(text):
    rows=[line.split() for line in text.splitlines() if line.startswith("MemAvailable:")]
    if len(rows)!=1 or len(rows[0])!=3 or rows[0][2]!="kB":
        raise ValueError("meminfo_schema")
    v=int(rows[0][1])
    if v<0:
        raise ValueError("meminfo_schema")
    return v//1024

def oom_count(text):
    rows=[line.split() for line in text.splitlines() if line.startswith("oom_kill ")]
    if len(rows)!=1 or len(rows[0])!=2:
        raise ValueError("vmstat_schema")
    n=int(rows[0][1])
    if n<0:
        raise ValueError("vmstat_schema")
    return n

def psi_totals(text):
    rows={}
    for line in text.splitlines():
        bits=line.split()
        if not bits or bits[0] not in ("some","full"):
            continue
        totals=[x[6:] for x in bits[1:] if x.startswith("total=")]
        if len(totals)!=1 or bits[0] in rows:
            raise ValueError("psi_schema")
        n=int(totals[0])
        if n<0:
            raise ValueError("psi_schema")
        rows[bits[0]]=n
    if "some" not in rows:
        raise ValueError("psi_schema")
    return rows

def sufficient_start(row):
    return all(type(row.get(k)) is int and row[k]>=MIN_START_MIB
               for k in ("available_ram_mib","available_disk_mib"))

def resource_summary(samples):
    if len(samples)<2:
        raise ValueError("sample_count")
    first,last=samples[0],samples[-1]
    memory=min(x["available_ram_mib"] for x in samples)
    disk=min(x["available_disk_mib"] for x in samples)
    oom=[x["oom_kill"] for x in samples]
    if any(b<a for a,b in zip(oom,oom[1:])):
        raise ValueError("oom_counter_reset")
    delta={}
    for name in ("cpu","memory","io"):
        before,after=first["psi"][name],last["psi"][name]
        if set(before)!=set(after) or any(after[k]<before[k] for k in before):
            raise ValueError("psi_counter_reset")
        delta[name]={k:after[k]-before[k] for k in before}
    return {"samples":len(samples),"min_available_ram_mib":memory,
            "min_available_disk_mib":disk,"oom_kill_delta":oom[-1]-oom[0],
            "psi_stall_delta_us":delta,
            "checks":{"ram_floor":memory>=MIN_RUN_MIB,"disk_floor":disk>=MIN_RUN_MIB,
                      "no_observed_oom_kill":oom[-1]==oom[0]}}

def search_observation(row, elapsed_ms):
    if not isinstance(row,Mapping):
        return {"status":"invalid_response","results":0,"elapsed_ms":elapsed_ms}
    status=row.get("status")
    allowed=("ok","partial","no_results","unavailable","insufficient","blocked",
             "busy","rate_limited","invalid_request")
    results=row.get("results")
    return {"status":status if status in allowed else "invalid_response",
            "results":len(results) if isinstance(results,list) else 0,
            "elapsed_ms":elapsed_ms}

def probe_passed(row):
    return (row.get("status") in ("ok","partial") and type(row.get("results")) is int
            and row["results"]>0 and type(row.get("elapsed_ms")) is int
            and 0<=row["elapsed_ms"]<=MAX_LATENCY_MS)

def assess(checks, probes, resources, overlap):
    required={"receipt_pin","migration_checks","comparison_checks","tls_checks","ocr",
              "installed_before","installed_after","runtime_unchanged","family_anonymous_denied",
              "family_cross_origin_denied","native_proxy_paths_denied","backup_integrity"}
    if not all_true(checks,required):
        return "acceptance_failed"
    if not all_true(resources.get("checks"),{"ram_floor","disk_floor","no_observed_oom_kill"}):
        return "resource_gate_failed"
    if overlap is not True or set(probes)!={"standard_backend","native_gateway"} or not all(probe_passed(x) for x in probes.values()):
        return "standard_observation_incomplete"
    return "standard_observed_external_gates_pending"
