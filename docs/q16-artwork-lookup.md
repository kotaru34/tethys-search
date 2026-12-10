# Q16 candidate: artwork and partial lookup cache

Q14R production e49af62e8df9dff008a1dcbd87f0a6749d2d5418 passed local/TLS checks.
Q15 isolated d58023b673c3423219527ec9ec1843e7a29c0e59: all three receipts passed
invariants. Two distinct public IQDB fixtures returned five references each;
second max reported similarity 91%, not identity proof. Lens consent succeeds
but final parser is schema_changed. Extended categories returned results;
Crossref/Bing News/Packagist strong, arXiv/DDG News refused, PyPI no results.
No promotion of those categories or Lens in this candidate.

Q16 proposes explicit artwork mode (IQDB, one consent-bound destination,
no URL upload or fallback). Distinct source links ranked by provider
similarity without generic-title deduplication. Retain partial fast previews
with nonempty evidence for 15 seconds, preserve errors/status, same chat only;
refresh still bypasses. Existing failure and no-store handling unchanged.
Requires CI, separate evidence-only migration and end-to-end live acceptance.
Native update on Tethys Core requires its own authorized target.
