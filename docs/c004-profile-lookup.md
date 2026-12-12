# Profile lookup and client validation

The operator reported a valid science-category Tor lookup being rejected
by the client, with an erroneous Standard profile in the error. A Tor fetch
was also explicitly blocked. The latter is a known C005 admission boundary,
not a provider or arXiv failure. No operator query text is retained.

Candidate native 0.6.1 enables snippet-only quick_lookup for the seven
already admitted profile search categories; use fetch_top=0. The backend
reuses the existing profile transport and relevance screen, followed by the
existing extractive quick summarizer. Evidence is attributed to the actual
URL, engine list and selected profile. Both client and gateway validate
profile provenance; one search request is charged to the existing budget.
Invalid arguments preserve a valid requested profile. Standard lookup
continues using its existing four categories.

Fetch remains pending: the independent accepted C005 pin enforces
smoke-only arbitrary Private/Tor access. Do not misuse its smoke flag to
bypass admission. A coordinated C005 revision and runtime receipt migration
must add a separately reviewed explicit fetch admission boundary and verify
the existing DNS/SOCKS, SSRF, browser and cleanup behavior on both profiles.
Current Search production is 1239113d and native 0.6.0.

Bing quality candidate 115dab5 exact offline and product gate passed
(48916168755 and 48916168848). This lookup candidate still needs its own
exact product CI, combined migration and actual guest acceptance.

## Combined revision migration

Use the existing separate Search candidate checkout and exact reviewed pin with `sudo python3 -B scripts/c004_profile_quality_migrate.py apply --revision <SHA>`. It verifies the recorded 17-check live profile gateway receipt, preserves the existing runtime seal, samples one public Bing response, advances only existing checkouts and revision manifests, and validates Private wiki + Tor science lookup, Standard lookup, denied fetch scope and service isolation. Rollback restores exact 1239113d bytes and source if possible. New Core `--profiles` smoke additionally checks science lookup and the requested-profile error. Update native import to 0.6.1 only after Search acceptance. This does not claim that Bing is repaired upstream or that C005 arbitrary Tor fetch is ready.
