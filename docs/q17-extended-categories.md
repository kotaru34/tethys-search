# Q17 candidate

Only Q15 guest-working providers: Crossref, Bing News, npm, crates.io,
Docker Hub, Packagist, Hacker News and Stack Overflow. No automatic
broader search, provider retries, keys, or change to Standard/Tech fan-out.
ArXiv and DDG News are disabled in this selected configuration because
the Q15 trial observed refusals; PubMed and PyPI are not promoted.
A failed Python package search is not treated as an authoritative absence.

The gateway and client recognize four new search-only categories. The
operator admits them only against the exact generated extended settings.
Legacy production configuration and installed video selection remain
valid. The selected config must pass pinned-image CI and a new isolated
guest trial before production promotion. Production settings/core restart
needs its own guarded transaction; this commit does not perform it.
Browser third-party image/video subresource privacy is a separate task;
image proxy remains unchanged.
