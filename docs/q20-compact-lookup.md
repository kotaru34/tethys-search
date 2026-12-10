# Q20 compact lookup candidate

Q19R is the accepted server baseline. Q20 separates complementary lexical
passages from ambiguity, using conservative shared context and explicit
multi-term query coverage. It does not certify identity or factual truth.
Ordinary bounded factual lookups select at most three excerpts with a tighter
per-excerpt budget; explicit larger budgets, ambiguous single-term searches,
and possible numeric disagreement retain up to five. Observed numeric pairs
are preserved even when the ordinary top results would omit them. Existing
source roles, exact snippets, cache scope, provider pool and quota unchanged.
No extra requests or model. topics_omitted remains a count of lexical passage
groups omitted, not a count of proven distinct entities.

Trial compares exact Q19R and Q20 on the same returned rows, public fixtures
only, no repeated refused engine. Require no expected-source rank regression,
at least two expected sources, aggregate >=10% JSON reduction on qualified
fixtures, preserved numeric contrast and single-term ambiguity, unchanged
production. The candidate is not deployed; all exact-pin CI and live trial
must pass before promotion.
