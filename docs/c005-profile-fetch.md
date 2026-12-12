# Profile Fetch candidate

C005 independent operator pin: 22a2722297d217e359d5c0bf0f396f83f0558fe7 (parent 2033cf64).
Only scripts/c005.py changes. The accepted retrieval module hashes and
dependency lock remain the same. The new job argument is a trusted
in-process callback checked before network work, before broker start
and before result return. The standalone CLI still cannot supply it.

The authenticated gateway adds fetch_profiles, a subset of the existing
admitted profiles in root-owned local.json. Both the gateway and root
backend enforce it; the root operator additionally requires the new
C005 pin and validates the existing C004 runtime seal before/after
the job. Reuse the accepted broker, offline renderer, URI validation,
SOCKS transport and origin-freshness snapshot policy. Cache keys include
principal, chat, profile and URL/mode. Profile mismatch is rejected.

This is source-level candidate only. Next: coordinated pin and receipt
transition (including exact rollback), guest public RFC fetch in both
profiles, official public v3 onion smoke, native registry update and
actual chat. Existing router audit and synthetic XFRM evidence remain
design-level; no real tunnel outage was observed.

## Migration candidate

Run `scripts/c005_profile_fetch_migrate.py apply --revision <reviewed SHA>` from the existing root-owned Search candidate checkout after exact CI succeeds. The existing worker modules remain pinned to 2033cf64; the independent operator checkout and its acceptance_revision move to the new operator-only pin. The migration snapshots exact before/after bytes and checks the current seal. It observes Private/Tor RFC fetch and the previously checked official public Tor Project onion address, plus one benign Ahmia query. Rollback restores the previous C005 and gateway pins and receipt bytes. Existing C004 worker settings and seal are retained. The video/package engine expansion requires a separate C004 lifecycle; this stage does not claim it is installed.
