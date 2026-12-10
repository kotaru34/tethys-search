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

## Authenticated paired trial and live acceptance
Sentinel #143 Search sequence 4: all nine checks true, exact Q19R versus Q20 on same provider responses. No blocked engines observed. JSON chars (baseline→candidate): Kirby 2008→2008, FRRouting 2044→1216, Ada Lovelace German 2047→1240, FreeBSD 2096→1377, Mercury 1787→1787. Qualified aggregate 8195→5841 (-28.7%); not tokenizer measurement. FRRouting and German expected targets rank 1 unchanged; Kirby and FreeBSD expected targets absent for both. Mercury ambiguity and five passages preserved. No numeric disagreement observed in live corpus; synthetic regression verifies retention. Search stage 989–1744 ms, not paired latency speedup. Sequence 5 production exact 79bc529, 13 local and 14 TLS checks true, real OCR and operator preflight, fast lookup 1269 ms and cache initial 874 ms, same evidence/remaining119s/unchanged quota. Fetch origin TTL0 no phantom continuation. Preserve Q20 backup. Native update still pending on Core.
