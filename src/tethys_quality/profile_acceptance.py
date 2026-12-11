"""C004 external router observation: failure is not proof of no packets."""
PHASES=("baseline","loss","recovery")
STATES=("expected_exit","distinct_standard","tor_verified","unexpected_exit",
        "http_error_received","invalid_response","transport_failed","proxy_failed","probe_unavailable")

def assess_phase(phase,observations):
    if phase not in PHASES or not isinstance(observations,dict) or set(observations)!={"standard","private","tor"}:
        raise ValueError("invalid_phase")
    if any(v not in STATES for v in observations.values()) or any(observations[k]=="proxy_failed" for k in ("standard","private")):
        raise ValueError("invalid_observation")
    if phase in ("baseline","recovery"):
        checks={"standard_reachable":observations["standard"]=="distinct_standard",
                "private_expected_exit":observations["private"]=="expected_exit",
                "tor_verified":observations["tor"]=="tor_verified"}
    else:
        checks={"standard_reachable":observations["standard"]=="distinct_standard",
                "private_no_successful_transport":observations["private"]=="transport_failed",
                "tor_no_successful_transport":observations["tor"] in ("transport_failed","proxy_failed")}
    return {"phase":phase,"observations":dict(observations),"checks":checks,"passed":all(checks.values()),
            "scope":"fixed_public_endpoint_observations_only"}

def assess_sequence(rows):
    if not isinstance(rows,list) or len(rows)>3 or any(not isinstance(r,dict) or not {"phase","observations"}<=set(r) for r in rows) or [r.get("phase") for r in rows]!=list(PHASES[:len(rows)]):
        raise ValueError("invalid_phase_sequence")
    for row in rows:
        if assess_phase(row["phase"],row["observations"])!=row:
            raise ValueError("phase_evidence_mismatch")
    complete=len(rows)==3
    return {"status":"observations_match_packet_evidence_pending" if complete and all(r["passed"] for r in rows)
            else "observations_failed" if complete else "incomplete",
            "router_packet_capture":"pending","reboot_docker_restart":"pending","full_onion_coverage":"pending",
            "private_tor_payload_admission":False,"automatic_promotion":False}
