# Search quality batch

Operator direction: Yuki is a trusted partner, including possible root and
Docker access. Keep the tool robust against accidental misuse and provider
failure, not adversarial against the operator. Preserve profile routing,
explicit errors, finite resource budgets and no cross-profile fallback.
No more authentication/privilege architecture for this phase.

## Google investigation (2026-12-07)

Directory: https://searx.space/
- search.chocolatemoo53.com: Google 712 ms, 100% success, general search
  Bing and Google, 773 ms, advertised SearXNG 2026.12.6+410179429.
- libresearch.space: Google 740 ms, 50% success, general DDG, 1033 ms,
  version 2026.12.4+e734a72f5. Anubis refused our direct web lookup.
  First instance not directly accessible via research tool either.
- Both advertise upstream SearXNG and IPv6; directory ingress network
  and advertised source do not establish egress IP, private proxy use,
  configuration, operator identity or API permission.

The directory checker is not a continuous Google SLA. Its source at
https://github.com/searxng/searx-space/blob/master/searxstats/fetcher/timing.py
makes two Google-specific HTML queries per cycle, requiring nonempty
results attributed to ordinary google; general tests are separate.
100% for these two samples is not long-term success.

Pinned production 8db8dcca1 has ordinary google/google images disabled
by default (not inactive). google cse and google cse images are separate
keyless upstream adapters using an unofficial public Custom Search
element endpoint and Blackle partner CSE identifier. Scope and quality
are not necessarily equivalent to ordinary Google. Reference:
https://github.com/searxng/searxng/blob/8db8dcca1/searx/engines/google_cse.py
https://github.com/searxng/searxng/blob/8db8dcca1/searx/settings.yml

Independent operator study:
https://github.com/mycelibre/utilibre/blob/main/docs/searxng-engine-review.md
Reports useful English/Spanish Google CSE results, ordinary Google
access denial, and unsuccessful IPv6 trial in October 2026. This is
evidence for testing CSE locally, not proof it will work from Tethys.
Do not rotate IPs to evade a provider refusal, disable TLS verification,
solve challenges, or consume unrelated public volunteer instances as
automated fallback. Public instances are research/reference only unless
their operator explicitly permits API use and the user enables it.
No private/Tor query or attachment forwarded to public instances.

## One batch, no installed checkout changes

Run scripts/c006_c007_search_quality_batch.py from a separate checkout on
the Search VM. No root required. Fixed public queries only, requests
existing loopback Standard core at 127.0.0.1:8080, reads /config, tests
loaded candidate engines with explicit attribution. No Docker changes,
restart, firewall changes, new daemon/account/database or new VM.
Ordinary upstream engine caches/cooldowns can change during real searches.
One probe per candidate, native cooldowns retained. Blocked providers
are excluded from later comparative text tests; no intentional retry.
If at least one candidate returns attributable results, compare up to
two additions (Google and CSE prioritized) on the same multilingual
public queries, excluding reported blocked providers. Existing semantic
pools are also tested. Explicit requested engine list in every receipt.
No empty-selector implicit default fallback. No private/Tor routing test.

Reports original and reranked top-five titles/hosts for fixed public
queries, engine availability, observed errors, response time, counts,
target-domain rank and serialized top-five bytes. Target-domain rank is
a navigation-quality proxy, NOT Precision@5/Recall@10 or verified
factual accuracy; manual relevance judgments needed for those.
Candidates remain unpromoted; no actual guest results yet. One sample
per query is not a stable latency benchmark or provider SLA. A successful
probe may still yield bad results. Composite pools can vary if an engine
is suspended, so compare requested_engines and engines_returned.

All three installed checkouts stay pinned. Future promotion should be
one reviewed package of pool changes, language hints, improved extraction
and measured quality with rollback, not a series of manual edits.
Private/Tor external acceptance is still a separate necessary routing
gate, unrelated to trusting Yuki. Never silently downgrade.
