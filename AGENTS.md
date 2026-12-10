# Agent working agreement

Read README.md, CHECKPOINT.md and relevant docs before changes. Work sequentially by checkpoint; update the checkpoint with commands, commit references, evidence and next action after each accepted stage. Do not mark planned or simulated tests as passed. Prefer upstream supported configuration, shared code and pinned dependencies. No extra LLM/embedding service. Do not alter inference, memory or existing proxy infrastructure without the specific integration step and operator approval. Do not publish private topology, credentials, query contents, attachments, logs, live config or actual host identifiers in Git. Use placeholders and sanitized examples. Validate external data as untrusted; enforce profile policy in the server, not in model instructions. No silent fallback across profiles, even on failure. Do not weaken SSRF protection, Chromium sandbox, TLS or routing isolation to make tests pass. No obligatory paid API. Record limitations and rollback instructions. Operator chooses irreversible infrastructure changes and license.

## Operator workflow (2026-12-05)

Git-first, operator-minimal. Prepare as much implementation, configuration, migration, tests, validation, rollback and documentation in Git as possible before any host mutation. Give the operator one reviewed, revision-pinned command per live checkpoint; it must perform necessary preflight, apply, smoke tests and a sanitized local receipt. Do not request broad temporary sudo for the agent or membership in the Docker group. Use Sentinel for independently verifying the receipt and live read-only behavior using the existing authorized session whenever valid; request new authorization only if necessary. If a gate fails, diagnose from bounded evidence, commit the fix and provide the next single command. Do not claim a deployment passed before actual evidence. Never silently change other hosts or unrelated services. Preserve state, secrets and existing access controls.

## Operator network policy (2026-12-06)

Tethys Search is IPv4-only. Reject IPv6 explicitly; no IPv6 dual-stack implementation or fallback. Do not change global VM/router IPv6 settings. All inter-host SSH/SCP transfers use the operator workstation; never establish new direct server-to-server SSH paths or weaken firewall/sudo policy. Operator commands are grouped per host without unnecessary login/exit commands. Use the existing dedicated private transit and VPS tunnel; router configuration is operator-owned, and upstream fail-closed behavior must be independently verified before private user payloads are admitted.

## Research-first provider integration (operator-approved, 2026-12-07)

This is a standing requirement for search engines, information sources, web
retrieval, reverse-image search, and other external services. Do not stop at
official API documentation, a generic provider comparison, or a single failed
request. Research how people actually accomplish the same task today before
choosing an implementation or declaring it impractical.

- Find existing maintained projects, libraries, browser extensions, adapters,
  public integrations, self-hosted tools, independent alternatives and forks
  (including forks made specifically to fix the problem at hand). Search issue
  trackers, recent commits/releases, discussions, community reports and relevant
  non-English sources as well as official documentation. Unofficial endpoints
  and accountless approaches are valid research candidates; a paid API or
  personal account is not a default solution.
- Inspect actual source code and relevant fixes, not just README claims.
  Identify the working request/response flow, supported inputs, output quality,
  required sessions/dependencies, regional/language differences, rate limits,
  challenge/JS behavior, schema drift and other operational edge cases. Find
  documented workarounds, alternative approaches and reasons previous attempts
  failed. Verify whether examples apply to the current upstream/pinned revision.
- Compare practical solutions against the real Tethys use case: quality,
  completeness, latency, context size, privacy/egress, cost, resource usage,
  maintainability, licensing and dependence on external accounts or services.
  Prefer reuse or adaptation of proven approaches over reinventing them.
  Researching a workaround does not authorize weakening TLS, sandbox or
  fail-closed routing, evading provider access controls, or sending private
  payloads to new services without authorization.
- Distinguish documented capabilities, developer/community claims, inspected
  implementation, offline tests and real guest evidence. A successful HTTP
  response or a nonempty result is not proof of relevance, exact identity,
  availability or provider reliability. Record source URLs, dates, relevant
  commits/versions, limitations, negative findings and unresolved questions.
- Turn findings into a concrete, bounded candidate and representative tests.
  Include realistic multilingual and difficult cases, compare against the
  existing baseline, and test exceptions and degraded behavior. Avoid repeating
  failed probes without a materially different hypothesis. Prefer one large
  research/implementation/acceptance batch over many tiny operator commands.
  Record results and the next step in CHECKPOINT.md and relevant research/
  acceptance docs, even when a candidate fails.

## Product and trust model (operator-approved, 2026-12-07)

Yuki is a trusted AI partner, not an adversarial tenant. Do not add more
privilege-isolation or credential-custody infrastructure merely to protect the
tool from Yuki's intentional root/Docker access. Keep the tool itself robust
against accidental misuse, provider failures and malformed responses: explicit
profiles, bounded requests, deterministic algorithms, clear structured errors,
and fail-closed tunnel separation. Never silently downgrade Private/Tor to
Standard. Preserve existing network and access policies.

Personal/family SearXNG in the browser is a first-class product interface.
Share useful engine selection, ranking, multilingual discovery and privacy
behavior between browser and AI clients; prefer a simple native UI and small
extensions over a second frontend or a tool-for-tool UI mirror. No extra LLM,
mandatory paid provider, new VM or database by default.


## External provider consent, broad video discovery and resource efficiency (operator-approved, 2026-12-09)

The operator authorizes ordinary provider consent flows for deliberately
selected external search services, including Lens. Avoid repeated consent
prompts or separate approval infrastructure for routine intended requests.
Use the normal provider interface and minimal session state; preserve explicit
profile selection, no silent cross-profile fallback, no undisclosed extra
uploads or provider expansion, and no fabricated acceptance or CAPTCHA bypass.
This authorization is not a request to create personal accounts, accept
payments, or transfer unrelated private data. Existing explicit attachment
authorization is a tool contract, not an adversarial security boundary; the
trusted harness can supply it for an intended reverse-image search.

Video search is a general web-wide discovery category, not a YouTube-only
catalog. Evaluate cross-site video indexes and independent platforms using
representative non-YouTube clips, Reddit/community posts, news and embedded
video pages, plus ordinary YouTube results. Distinguish an indexed video
result from a mere web-page reference and verified video metadata; do not
invent playback URLs or stream video as part of search. DDG Web remains
useful; health of its image/video/news adapters is separate. Retain proven
engines and use finite budgets, native cooldowns and small evidence-driven
pools rather than querying every provider. Prefer native SearXNG adapters,
short-lived in-memory/session state, bounded concurrency and response sizes,
no additional always-on services, no extra LLM and no automatic full-page
or video fetch per hit. Do not retry refusals without a new hypothesis.


## Yuki integration choice (operator-approved, 2026-12-10)

Prefer a native Open WebUI Workspace Python Tool with one shared search_web
function for Yuki's normal chat. Shell toolkit is a fallback/library, not
the primary model interface. MCP may be a later client for other agents;
no additional MCP daemon merely to integrate the existing WebUI. Use
actual current chat attachments and native reserved arguments, no model
filesystem paths. Keep unrelated tools/model settings intact, avoid
colliding built-in web search, and validate from the actual WebUI namespace.

## Retrieval caching (operator-approved, 2026-12-10)

Use caching where relevant, especially repeated document retrieval and
reading windows. Prefer bounded short-lived in-memory/session snapshots
and existing services; do not introduce a database or daemon by default.
Separate user/chat/profile and request variant; respect origin freshness
and no-store/no-cache, avoid stale fallback and raw attachment retention.
Preserve provenance, original retrieval timestamps and explicit refresh.
Cache hits must not trigger upstream traffic or consume upstream execution
quota. Expose continuation limits, cache expiry and rate-budget diagnostics.
Do not treat cached reachability as current availability or verified identity.
