# Cause shape from evidence, not from an outcome name. The first version mapped outcome
# names straight to shapes, which asserted a cause from a single observation. A refusal on a
# home exit can be volume, a client signature, or the instance itself. Shape is recorded only
# when there is evidence for it.
from .ledger import OUTCOMES

EXECUTABLE = ('challenge', 'insufficient')
VOLUME = ('rate_limited',)
OURS = ('parser_error',)
TRANSPORT = ('network_error',)


def cause_shape(evidence):
    if not isinstance(evidence, dict):
        raise ValueError('evidence_shape')
    outcome = evidence.get('outcome')
    if outcome not in OUTCOMES:
        raise ValueError('outcome_scope')
    signals = [x for x in (evidence.get('signals') or []) if isinstance(x, str)]
    observed = int(evidence.get('observations') or 0)
    if outcome in EXECUTABLE:
        if 'challenge_gate' in signals or 'no_content_shell' in signals:
            return 'client-shaped', 'executable', outcome
        return 'unattributed', 'no action claimed', outcome
    if outcome in VOLUME:
        if evidence.get('retry_after') is not None or observed >= 2:
            return 'volume-shaped', 'quarantine', outcome
        return 'unattributed', 'quarantine only', outcome
    if outcome in OURS:
        return 'our-side', 'fix parser', outcome
    if outcome in TRANSPORT:
        return 'transport-shaped', 'retry later', outcome
    if outcome == 'access_denied':
        # Whether a denial follows the exit, the client or the instance is known only when
        # the same target is compared across client types on the same exit.
        if evidence.get('same_exit') and observed >= 2 and 'client_differs' in signals:
            return 'client-shaped', 'executable', outcome
        return 'unattributed', 'no cause claimed', outcome
    # Measured 2026-12-28 on the same exit and the same target: the plain path was
    # refused state while an executing path on a different client signature produced
    # result rows, repeatedly. A difference that follows the client signature, proven by
    # repetition, is a client shape whatever the outcome name is, and it is executable.
    if evidence.get('same_exit') and 'client_differs' in signals and observed >= 2:
        return 'client-shaped', 'use the path that produced results', outcome
    if outcome == 'no_results':
        # An empty result list is not a failure and has no cause.
        return 'unattributed', 'not a failure', outcome
    return 'unknown', 'no cause claimed', outcome


def observed_shape(outcome, observations, same_exit, signals, retry_after=None):
    # Kept separate from cause_shape so a single observation is never reported as a cause.
    return cause_shape({'outcome': outcome, 'observations': observations,
                        'same_exit': same_exit, 'signals': signals, 'retry_after': retry_after})
