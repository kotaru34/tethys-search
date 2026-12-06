# C002U — official upstream maintenance candidate (2026-12-06)

## New upstream evidence

The upstream SearXNG PR #7013 was closed in favor of #7027. PR #7027 was merged at 10:44 UTC on December 6, 2026, into 8db8dcca1d56edcc537a5094384b6d32fa264ae4. It corrects Accept-Language construction and removes a redundant DDG-specific language-header override. It closes #6986 and #6779. This is a newly available upstream maintenance fix, not a local challenge-solving or client-identity patch. It does not prove that our origin access will be restored. Upstream integration jobs passed.

Official GHCR image for tag 2026.12.6-8db8dcca1 was independently pulled in our GitHub Actions registry job 146068799024, run 47645319633. OCI revision and linux/amd64 platform verified; immutable digest ghcr.io/searxng/searxng@sha256:14f88ab9eea04b0ac5466d9b55bb6d8bb0cc513b016e24cc126fc095636ed583, image ID sha256:8404fde257a45cae6996d68efdb8b7ea95e0cd242efb411793cea3f605523078. Pin this digest; do not use latest. This verifies image metadata, not signatures or live provider functionality.

DDGS latest repository commit for 9.16.1 is 8e74959141106702645020dcb853c6453b5e5195. Immediately preceding 92ab0812340dfc8f3be29e7bb6422baf86f3f8cc explicitly adds disabled=True to Google. The registry skips disabled classes, and its selector may fall back to auto if no matching engine exists. This explains the missing Google backend in C002P and why auto CLI success cannot prove Google/DDG provenance. Do not install an obsolete release or re-enable a disabled engine just to circumvent origin denial. Native DDG remains the first candidate for recovery using the maintained official SearXNG release.

Google adapter itself is unchanged in the new upstream revision; it removes Accept-Language in its own request builder. C002A recorded HTTP 403, and DDGS explicitly disabled Google. No verified Google repair, authorized full-web API credential, or provider access restoration has been obtained. Do not run another targeted rejected Google probe for this release. Keep its explicit selection available and C002Q open. No paid dependency, third-party Google result substitution, copied cookies, custom fingerprint or automated challenge handling.

## Operator command and rollback

Use scripts/upstream_candidate.py apply at the exact approved Git revision after offline CI PASS. Preflight checks existing C002WD receipt, working config hash, production image, memory, loopback and network. Pull the immutable candidate from GHCR. Test in disposable container on the existing standard Compose network with separate temporary settings/secret/cache and dynamically assigned loopback port, 1536 MiB RAM limit. Check Wikipedia EN/DE, Wikidata, Bing and Brave. One isolated DDG query; run a second distinct language/query only if first succeeds. Refusal or regression stops candidate and removes its container/cache; production stays unchanged. No route changes and no Google queries.

If all candidate tests pass, promote using compose.upstream.yml, which differs from original compose.yml only in the image. Recreate only core, retaining existing settings, secret and persistent cache; recheck pinned image/ports, Wikimedia, Bing, Brave and DDG. If production regression occurs, recreate original pinned core and restore the known previous settings if needed; verify Wikipedia on rollback. No broad sudo for agent, volume deletion of production data, or public ingress. Candidate image remains cached. A forced interruption may require reviewing the named checkpoint receipt and container state; automatic rollback covers caught errors, not power loss. Production cache is retained, not snapshotted. After successful promotion, canonicalize the new pin in compose.yml in Git with acceptance evidence; do not rerun old baseline scripts before canonicalization. If candidate fails, original compose stays canonical. Receipt /var/lib/tethys-search/acceptance/C002U.json; independent unprivileged verify available. C002Q is not fully accepted until Google also works or the operator explicitly changes scope.

## References

- https://github.com/searxng/searxng/pull/7027
- https://github.com/searxng/searxng/pull/7013
- https://github.com/searxng/searxng/commit/8db8dcca1d56edcc537a5094384b6d32fa264ae4
- https://github.com/deedy5/ddgs/commit/92ab0812340dfc8f3be29e7bb6422baf86f3f8cc
- https://github.com/deedy5/ddgs/blob/8e74959141106702645020dcb853c6453b5e5195/ddgs/engines/__init__.py
- https://github.com/kotaru34/tethys-search/actions/runs/47645319633
