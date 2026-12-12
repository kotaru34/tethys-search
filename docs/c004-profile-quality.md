# C004 real-chat quality regression

2026-12-12: operator screenshot confirms native Tor search execution,
a Bing Web result set matching a single generic word rather than the
full query, DDG suspended/access denied, and repeated native calls.
The earlier FreeBSD smoke established transport, not multi-term quality.
No private query, output, screenshot or account identifier retained here.

Research:
- https://github.com/searxng/searxng/issues/4964 documents the first-word
  symptom in multiple installations.
- https://github.com/searxng/searxng/pull/6671 merged September 11 2026;
  changes locale handling, mixed reviewer observations.
- inspected pinned source https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/bing.py :
  full query is encoded, setlang/cc depend on engine_region, cc omitted
  for us/cn/ru; web does not use the shared get_locale_params helper.
- https://github.com/searxng/searxng/issues/6944 November 13 2026 suggests
  missing market parameter as a possible cause; closed without acceptance
  under upstream AI policy. Not verified on Tethys. Do not treat it as a
  confirmed repair, nor change provider identity/evade refusal.

Candidate: conservative lexical screen only for Bing-only results on
three-or-more substantive multiword queries. Keep other provider hits,
short queries and profile attribution. Count omitted weak rows and
return insufficient/low_relevance if all candidates filtered. This
can omit relevant paraphrases, especially languages with morphology;
offline tests include benign English, German and Ukrainian examples.
No changes to provider configuration or native schema. Candidate is
not deployed.

Read-only guest probe at the reviewed exact pin compares the same
public response before/after filtering, reports counts and target
ranks; stops on explicit refusal. Does not verify locale cause, nor
automatically promote. Subsequent migration must retain existing
profile seal and exact rollback; provider choice needs live quality
evidence. The screenshot's repeated calls may be model-driven; the
existing six-per-minute budget is distinct from relevance quality.

The read-only probe isolates Bing Web with the existing root transport, explicitly excludes DDG after the observed refusal, and stops if Bing refuses. The model contract cannot select arbitrary engines. The two fixed cases sample different locales and topics, not a controlled locale A/B.
