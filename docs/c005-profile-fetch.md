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

## Live trial and revised fixture

Operator receipt da0587e: Private RFC HTTP 200, 2975 chars / 8651 ms; Tor RFC HTTP 200, 2975 chars / 9312 ms; Tor Project onion root HTTP 200, no_extracted_text / 9831 ms in documentation mode. Automatic rollback restored exact C005 pin, gateway state and seal. Exact prior CI passed (48920273905). Root cause of empty extraction not established. New candidate tests root in auto mode plus official Debian About page; at least one must return real identified content. Ahmia actual results separately reported; no results do not negate verified fetch transport. Production remains 9f3793c until successful migration.
Sources checked 2026-12-12: https://onion.debian.org/ lists the official www.debian.org v3 onion; https://www.debian.org/intro/about.en.html is a static content-bearing document. Actual onion content remains to be verified on guest. The initial test explicitly selected documentation mode, which excludes automatic Chromium rendering. The new test changes mode on the original home page and also tests an independent static origin, retaining both observations and requiring at least one substantive result. Core smoke uses the static Debian page. No extraction algorithm changes are claimed.

## Live acceptance

2026-12-12 operator receipt db0ed9fb082ae6062ceff54c9e0e69f02164a40e: profile_fetch_ready_native_update_pending; all 13 required checks true. Private RFC HTTP 200 / 2975 chars / 8612 ms; Tor RFC HTTP 200 / 2975 chars / 9032 ms; Tor Project v3 onion auto HTTP 200 / 1224 chars / 9748 ms, trafilatura, same origin and marker matched, zero warnings. Independent Debian onion page unavailable / 20090 ms; underlying cause not established. Ahmia returned 3 valid Tor-profile onion results, no engine failures. Actual C005 operator pin 22a2722 and prior worker modules retained. Current production Search db0ed9f; generated native 0.7.0 import and Core registry/chat evidence pending. Core smoke now uses the successful public onion fixture in auto mode and explicitly checks Ahmia provenance. Image provider availability is reported separately from the required retrieval and onion checks. Video/package pools still require C004 lifecycle.
The successful auto result used Trafilatura, not Chromium. Core smoke no longer repeats the failed Debian fixture. The native generated source itself is unchanged from db0ed9f.

## Core acceptance and registry mismatch

2026-12-12 Core operator receipt at d3c618a: generated native source SHA-256 92c1ada54f6793cc9d8c528148caa925935bb8cd589a516be89e22c0bebd38d8, actual Open WebUI version verified, 12/13 checks true, owui_client_ready_media_review. Private image 3 hits/4535 ms; Tor image unavailable/4744 ms. Private fetch 2975 chars/8609 ms; Tor fetch 2975 chars/19316 ms; Tor Project onion 1224 chars/9292 ms; Ahmia 3 results/6012 ms; Tor science lookup 3 excerpts/4690 ms. Both wiki searches passed. Registry check found active same-ID tool and stored spec, but source hash, newline-normalized hash and 0.7.0 version did not match. Registered version is not identified by the receipt; no claim that Yuki uses the new source. Next: explicitly update existing tool editor with exact artifact Python source and recheck registry, then live chat. Search runtime remains db0ed9f. Tor image cause not established.

## Registry follow-up

Operator follow-up registry receipt: active and stored spec true, version_0_7_0 now true, exact and normalized source still false. The specific difference is unknown. Added optional read-only --diagnose comparison with expected generated source inside Core; bounded output gives hashes, counts, line coordinates, whitespace and AST comparison flags. AST equivalence is diagnostic only; existing exact-source acceptance unchanged. Generated tool source remains the accepted 0.7.0 artifact. Search runtime unchanged.
