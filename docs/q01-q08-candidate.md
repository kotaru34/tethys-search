# Q01–Q08 search quality candidate

Code: `47fc83f6a84ced230dbdc67c30cb45eb726b49ea`. Status: implementation and CI passed; real Search VM trial pending. No deployed service modified.

## Research-to-implementation decisions

- [Pinned SearXNG settings loader](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/settings_loader.py), [engine settings](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/settings.yml), and [result aggregation](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/results.py): use native categories and conservative weights; native aggregate score multiplies contributing engine weights. Keep UI native. Browser and API share pools, not an identical second-pass ranking algorithm.
- [Bing issue #6937](https://github.com/searxng/searxng/issues/6937) documents irrelevant responses; cause on this VM not established. Prior operator benchmark also returned irrelevant Bing Web. Exclude Bing Web from default candidate pool, retain Bing Images/Video independently. [Google CSE #6524](https://github.com/searxng/searxng/issues/6524) and [#6518](https://github.com/searxng/searxng/issues/6518) report relevance/availability issues. Google, Google CSE and CSE Images are loaded disabled-by-default for explicit public tests, not declared working. No challenge bypass or public instance dependence.
- [Pinned GitHub engine](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/github.py) uses repository search sorted by stars. Candidate API transforms an exact owner/repo input to repo:owner/name and prioritizes an exact canonical repository link, rather than relying on stars alone.
- Lens: prior [research](google-lens-research.md) plus inspected [PicImageSearch](https://github.com/kitUIN/PicImageSearch) Google Lens adapter blob 85b50dd49ad9eaf08757cc7e3d22e95c59171246 and parser blob 0f6bc78dd1da81a206e0a2483386e1b682c4036b. Normal multipart /v3/upload with encoded_image; bounded Google/Lens result navigation; udm 37/44/48 product/visual/exact tabs; known result card classes. These are implementation clues, not a confirmed live API. No dependence on PicImageSearch runtime or copied browser identity. No credentials/session replay, CAPTCHA bypass, automatic re-upload or private/Tor upload.
- Candidate visual discovery suggests ordinary marketplace queries using explicitly supplied description and repeated title tokens across hosts. No second upload and no automatic additional search; no identity or availability assertion.

## Candidate behavior

Policy and API: src/tethys_quality/{policy,rank,api,measure,visual_discovery}.py. Standard DDG/Seznam/Yahoo + Wikimedia; Tech broad web + GitHub/Stack Overflow/Arch Wiki; Git exact repo; native Wiki/Tech/Git tabs. Bing Images, YouTube/Bing Videos. Curated 26-engine trial inventory; other existing production engines are untouched, and permanent removals are not approved. Yahoo weight 0.65 to limit overlapping web indexes; disabled experimental engines can be explicitly probed. API language validation and auto/default native behavior, conservative ranking preserving strong first results, exact repo match, bounded title/URL/snippet relevance, modest diversity, tracking-only dedup, distinct same-page image variants, and compact character budget. Quick Lookup reuses existing deterministic evidence extraction and optional bounded C005 document fetch. Native UI uses native weights, not the API reranker. No extra long-lived service, VM, database or LLM.

VM receipt compares fixed public queries across EN/DE/UK; FRR/PVE/GitHub, German broadband, Ukrainian utility, NVIDIA, Wiki, image and video plus regional Amazon.de/eBay.de/AliExpress references. Explicit engine probes Google/CSE/CSE Images/Fynd/Mwmbl/Seznam/Yahoo. Compare result counts, attribution, target rank, elapsed time, top results, serialized character size. Target hits are navigational checks, not full relevance labels or Precision@5/Recall@10. Compare native and API candidate ranks independently. Browser probe verifies native config/home/HTML POST search and reports external media markup; it does not render in a real browser or prove browser request privacy. API test exercises candidate functions in-process, not deployed Yuki endpoint. Private API denied. Quick Lookup with/without optional fetch; fetch experiment skipped on partial/failed first search. Lens uses one previously used licensed public Nalgene image with explicit consent flag only, plus negative admission checks. Provider failure is reported separately from infrastructure checks, not proof of success.

## CI at exact code revision

- [Offline regression](https://github.com/kotaru34/tethys-search/actions/runs/47718815938): 91/91.
- [Quality candidate](https://github.com/kotaru34/tethys-search/actions/runs/47718815924): 25/25 focused tests, syntax compilation, actual pinned upstream pure YAML merge with all 26 engine names verified.
- [Evidence candidate](https://github.com/kotaru34/tethys-search/actions/runs/47718815960): 207/207 (includes focused tests), real isolated systemd worker, Unix peer IPC, nginx TLS roles, local/remote install/rollback fixtures. Fixtures use mock providers/operator/firewall where documented. No actual trial SearXNG image boot or live Google/Lens proof. Local container could not clone via DNS; repository implementation was performed via GitHub and validated by Actions.

## One operator command block (Search VM)

Run once on Search VM. Existing checkouts remain pinned. Fresh root-owned candidate path required; if already exists, inspect rather than overwrite or delete blindly.

```bash
REV=47fc83f6a84ced230dbdc67c30cb45eb726b49ea
sudo git clone --single-branch --branch c006-c007-evidence --no-checkout https://github.com/kotaru34/tethys-search.git /opt/tethys-search-q &&
cd /opt/tethys-search-q &&
sudo git checkout --detach "$REV" &&
test "$(sudo git rev-parse HEAD)" = "$REV" &&
sudo python3 -B scripts/c006_c007_q_batch.py --revision "$REV" --public-lens
```

Omit --public-lens to skip the one public image upload. No personal image, cookies, account or credentials provided to Lens. Requires >=1800 MiB available RAM; trial uses already installed pinned image, existing Standard IPv4 bridge, 1024 MiB RAM/no extra swap, 1.5 CPUs, 192 PIDs, new temporary config/secret/cache and no published port. Verifies same observed Standard exit before public queries, checks original C005 before/after, core identity/settings fingerprint, host listeners, no leftover guard. Normal completion and handled interrupts remove only the owned labelled container; abrupt SIGKILL or Docker daemon failure can leave it. Do not remove unrelated containers; inspect owned org.tethys.quality-trial label if cleanup unconfirmed. Output is one JSON receipt; candidate_batch_completed_review_required means infrastructure checks passed, not that providers passed. Review probes even on a failed status. Existing engine calls are ordinary bounded public samples; no automatic retry after a provider block within a sample group.

## Remaining work / boundaries

Browser UI extension for local-photo upload, visual preview handling, live Chromium Lens fallback, deployed API promotion, browser packet/privacy verification and exact product identification are not implemented/accepted by this batch. C005 Chromium is offline behind a GET-only broker; adding arbitrary POST/network access just to make Lens work would violate the accepted boundary. Evaluate HTTP receipt before designing a narrowly scoped normal Chromium flow. Existing private/Tor external router/reboot gates remain pending. A real Standard settings change must account for the original C004 exact C003 settings check and preserve C005 runtime verification through a reviewed reversible migration. No update of existing runtime checkouts merely to get this candidate.
