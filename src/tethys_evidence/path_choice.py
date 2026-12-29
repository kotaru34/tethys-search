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
from tethys_quality.ledger import failure_shape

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
    """The path that produced the rows is recorded as that path. A row is a result; a status
    is not, so an outcome that produced rows is recorded as ok."""
    from tethys_quality import ledger
    return ledger.record(state, profile=profile, scope=scope, target_name=engine, path=path,
                         outcome="ok" if rows else outcome, elapsed_ms=int(elapsed_ms),
                         challenge=challenge)
