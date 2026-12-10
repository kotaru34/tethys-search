# Q19 — lookup relevance candidate

Observed real-chat latency is around 1 second, but factual lookup may prioritize generated art, collections and short video captions over reference pages. The model also over-expanded an explicitly short user query. Private chat query and source content are not retained here.

Q19 uses deterministic source-role ranking, not a truth classifier. For non-media factual lookup, downrank generated art, pin collections and media; omit weak media candidates only when relevant web/reference evidence exists. If only weak leads exist, mark partial / leads_only and do not cache them. Explicit media lookup retains media. Reference roles are not official-source or identity verification. Preserve ambiguous interpretations, numeric disagreements and one bounded search call.

Replace frequently refused Google CSE with already admitted Seznam in the fast pool only (DDG + Seznam + Wikipedia; tech DDG + Seznam). Full search configuration unchanged. This is a candidate based on earlier Q10 working Seznam, not Q19 guest acceptance. Compare fixed public fixtures before promotion. No retry on refusal.

Native instruction honors exact short requests and minimal disambiguation, default context budget. Cache hit status reports actual client timing separately from original lookup_ms; cache remaining seconds exposed. Full lookup TTL 120 s, partial 60 s; same-chat scope, refresh bypass unchanged. No cache of leads_only. More stability between conversational turns trades off fresh results; explicit refresh remains available.

Q17 production unchanged. Require exact-pin CI and guest validation before rollout. Core relay accepted but sudo unavailable at initial probe; native tool update pending.

Q19 migration candidate: scripts/c006_c007_q19_migrate.py trial compares exact Q17 ranker and Q19 on the same returned rows, with fixed public fixtures and no repeated refused engine. Require at least two expected source targets, no rank regression on observed targets, bounded latency and unchanged production. The apply phase requires exact trial receipt, pins, backup, real operator and local/TLS acceptance; no C005 or SearXNG config update. No live acceptance yet.

## Authenticated live trial, issue 142 sequence 4
All six checks true. DDG/Seznam/Wikipedia returned results without blocked engines. Python expected source rank 1→1 (1003 ms); FRRouting 4→1 (1069 ms); ambiguous Mercury 5 groups (1315 ms); character Kirby reference preview but expected domains absent for both rankers (1673 ms), one weak source omitted. Candidate JSON slightly larger on these fixtures due to source role metadata. Trial status succeeded and receipt atomically saved, but process exit 1 due to stale Q16 success enum; corrected in migration-only follow-up with regression test and exact prior receipt compatibility, no re-upload or repeat search. Production remains Q17 until verified apply.
