"""Cause-gated path choice for a search request. Plain HTTP first; the executing path is used
only when the failure is fingerprint- or JS-shaped, never when it followed the exit.

This is the part of the plan that was a rule and not a decision in code: the listener recorded
"browser" for every search whether or not plain HTTP had produced the result. The ledger keeps
the three facts apart, so the choice must be made from evidence and the path that produced the
rows must be recorded as that path.

Keyless Google paths stay plain HTTP until an observation shows a client-shaped failure. A
volume-shaped or IP-shaped outcome does not reach a browser: a browser cannot answer a refusal
that follows the exit, and a single observation names no cause.
"""
from tethys_quality.shape import cause_shape
from tethys_quality.ledger import failure_shape, OUTCOMES, PROFILES, SCOPES

PLAIN = "http"
EXECUTING = "browser"
# A verdict is a verdict. Widget challenges can be passed; a rate limit or a denial on the same
# exit with no client difference is not something a browser solves.
NEVER_ESCALATE = ("rate_limited", "access_denied", "network_error", "suspended")


def choose(evidence):
    """(path, reason). reason states what the evidence allowed, not what was assumed."""
    if not isinstance(evidence, dict):
        raise ValueError("evidence_shape")
    outcome = evidence.get("outcome")
    if outcome not in cause_shape({"outcome": outcome, "observations": 1}):
        raise ValueError("outcome_scope")
    if outcome == "ok" and evidence.get("rows"):
        return PLAIN, "plain path produced rows"
    shape, action, _ = cause_shape(evidence)
    if shape == "unattributed":
        # No cause is claimed from this evidence, so nothing is escalated on it. A denial
        # that has not been compared across client types on the same exit may follow the
        # exit, and a browser cannot answer that.
        return PLAIN, "no cause claimed from " + str(int(evidence.get("observations") or 0)) + " observations"
    if shape == "client-shaped":
        return EXECUTING, "shape " + shape + "; the difference followed the client signature"
    js_shape, reason_code = failure_shape(evidence.get("outcome"))
    if js_shape == "js_shaped" or action == "executable":
        return EXECUTING, "shape " + js_shape + "; a page that executes can answer this"
    if js_shape == "ip_shaped" or shape in ("volume-shaped", "transport-shaped"):
        return PLAIN, "shape " + js_shape + "; a browser cannot answer a refusal that follows the exit"
    return PLAIN, "no path change claimed for shape " + shape


def record(state, profile, scope, engine, path, outcome, elapsed_ms, challenge="not_challenged", rows=0):
    """The path that produced the rows is recorded as that path, and the rows are recorded
    against that path, so a later reading can say which path answered. A row is a result; a
    status is not, so an outcome that produced rows is recorded as ok."""
    from tethys_quality import ledger
    row = ledger.record(state, profile=profile, scope=scope, target_name=engine, path=path,
                        outcome="ok" if rows else outcome, elapsed_ms=int(elapsed_ms),
                        challenge=challenge)
    counts = dict(row.get("rows_by_path") or {})
    counts[path] = counts.get(path, 0) + int(rows)
    row["rows_by_path"] = counts
    return row


def path_from_record(state, profile, scope, target_name):
    """The path the record already proves, before a request is made.

    A shape is named only from evidence, and the record is evidence when it holds more than one
    observation. Precedence is stated, not implied:
      1. a record with one observation names no path, so the plain path is still tried first;
      2. rows on the plain path keep the plain path - it produced a result;
      3. rows through the executing path and never through the plain one are a difference proven
         by repetition, so that path is used and no request is spent proving it again;
      4. rows through both paths: both answered, so the cheaper path is tried first;
      5. a gate the record shows as passed, or reached and not passed on a shape a page can
         execute, uses the executing path;
      6. a refusal not compared across client types names no cause and changes no path.
    """
    if profile not in PROFILES:
        raise ValueError("profile_scope")
    if scope not in SCOPES:
        raise ValueError("scope_scope")
    row = state.get((profile, scope, target_name))
    if not row:
        return PLAIN, "no record for this engine"
    observations = int(row.get("observations") or 0)
    if observations < 2:
        return PLAIN, "the record holds " + str(observations) + " observations; no cause is named from them"
    by_path = row.get("by_path") or {}
    by_rows = row.get("rows_by_path") or {}
    plain_rows = int(by_rows.get("http") or 0)
    executing_rows = int(by_rows.get("browser") or 0)
    if plain_rows:
        return PLAIN, "the plain path produced rows for this engine"
    if executing_rows and not by_path.get("http"):
        return EXECUTING, "the record shows rows only through the executing path"
    if executing_rows and by_path.get("http"):
        return PLAIN, "both paths answered this engine; the plain path is tried first"
    challenge = row.get("by_challenge") or {}
    if row.get("solved"):
        return EXECUTING, "the record shows this engine passed a gate"
    outcome = next(iter(row.get("by_outcome") or {}), "unknown")
    if challenge.get("unsolved") and cause_shape({"outcome": outcome, "observations": observations,
                                                  "same_exit": True, "signals": ["challenge_gate"]})[1] == "executable":
        return EXECUTING, "shape client-shaped named from " + str(observations) + " observations in the record"
    return PLAIN, "no path claimed from the record"


def write(state, path):
    from tethys_quality import ledger
    return ledger.write(state, path)
