# Yandex removal, in progress, 2026-12-28 (seventh session)

Branch fix/search-failure-resilience. Local clone /home/kotaru/tethys-search-work. Standard profile only. Production untouched. This stage is NOT complete and nothing here is committed or pushed. State as it stands at 2026-12-28 12:58 UTC.

Done in code, uncommitted:
- provider_policy.py: yandex_cbir entry removed. Remaining providers carry role and path fields stating which path produced results, from the measured record (Bing Visual page rows, Lens executed page rows; Bing knowledge API and Lens static read produced none).
- gateway_contract.py: admission is by role, no implicit fallback. ROLE_DESTINATIONS is the single source of truth: duplicate -> tineye_searxng; visual_similarity -> bing_visual, google_lens, iqdb; product -> bing_visual, google_lens; anime_scene -> trace.moe. Exactly one explicit destination per request. VISUAL_PROVIDERS list updated with Yandex gone.
- visual_transport.py: upload lane admits only providers whose own path produced results (bing_visual, google_lens, iqdb). Yandex endpoint pair removed from the allowed host/path table. Yandex call branch removed.
- visual_normalize.py: yandex_results parser and yandex_source_index removed. Provider own-host filter renamed to PROVIDER_OWN_HOSTS, no provider name inside it. PROVIDERS list without Yandex. passport.yandex login marker removed.
- tests/evidence/test_gateway_contract.py: fixtures moved from yandex_cbir to bing_visual; added explicit tests that a removed provider is refused rather than reassigned, and one destination per role. Role-based admission means a provider is refused only outside its role, so the old blanket exclusion test was rewritten, not deleted.

Broken, must be fixed before this stage can be called done:
- tests/evidence/test_visual.py fails at import: it imports the removed yandex_results. Its Yandex-section tests must be removed with the parser, and the generic association tests must move to a provider that actually emits them.
- source_index and correlate_source now have no caller. The association feature existed only because one provider published image rows and page rows as separate sections; no remaining provider does. Either it serves a real provider or it is deleted. Dead code stays out.
- SCHEMA_SECTIONS still holds the Yandex page vocabulary; only its sections are used by the remaining providers, the rest is unreachable. Needs trimming to what is actually emitted.
- Not touched yet: deploy/family-visual/integrated.js and index.html selectors still default to visual_similarity:yandex_cbir; deploy/open-webui/native_adapter.py tool description still says other visual modes use Yandex; src/tethys_evidence/yuki_adapter.py still assigns Yandex for non-anime modes; src/tethys_evidence/upload.py and src/tethys_quality/profile_visual_runtime.py still list yandex_cbir as admitted; tests/browser/test_family_visual.cjs asserts a Yandex row; scripts/c006_* fixtures still name it.
- Text lane: Yandex was never installed on the isolated profile workers, so no text engine removal is needed there. The text goal stays as written in the instructions.

Verification at this point: not run for the whole suite after these edits. Earlier verified baseline: full offline suite 748 passed, 2 skipped, 4 pre-existing failures unchanged, before the Yandex edits. Run the suite only after the test file is fixed.

Order to finish: fix test_visual.py imports and move or delete the association path, trim SCHEMA_SECTIONS to what is emitted, update adapter assignment and tool description, UI selector and default, upload and runtime provider lists, browser test, scripts fixtures. Then run the suite, commit, push, write the completion checkpoint.

Rule that carried me wrong in this session: I answered questions that were not asked. Output must be the thing asked for, nothing around it.
