# C003–C008 coordinated transition candidate

Accepted pins: Evidence Q20 79bc5297caf1f2a5d30fef01f11b875c846bd562; Transport 317d8e3afda30cc84d63066b1d4da2f4bd2940d7; unchanged C005 2033cf64f69c7539de44d2ae2ffe95d45263629e. The pure transition validates the existing generated Standard settings and old manifests, preserves all identities, unit/credential hashes and the original C003 rollback baseline, and derives new Evidence/Transport pins plus family-only ingress and footer settings. No C009/C010 involvement. Do not use the historical Q20 evidence-only migration for this package: it does not switch the transport renderer or the SearXNG settings.

Rollback validation permits each state file to be byte-identical to one of the known before/after versions (including partial apply) but rejects arbitrary third-state edits. Container identity, TCP listeners, core secret and firewall must remain unchanged. The pure tests do not establish live deployment. Before any core restart, capture the existing CSE diagnostic because in-memory metrics may be lost.

## Search operator candidate

New `scripts/c006_c007_product_migrate.py` has inspect/apply/verify/rollback. Inspect checks accepted Q20 and Transport manifests, C005 parity, active socket inventory, absence of an in-flight job, exact settings and generated ingress, then captures sanitized local CSE metrics without external searches. Apply repeats the gates, transfers both reviewed pins locally, creates a private revision-specific before/after state bundle, stops admission only in a maintenance window, switches the existing two checkouts and manifests, verifies actual service-user imports, tests nginx configuration, restarts only the existing SearXNG core and HUPs the dedicated ingress. No unit/account/firewall/secret/C005/C004 changes. Existing local OCR/search/fetch and TLS smoke must pass; URL grant ownership and unsafe scheme checks do not upload any image. Anonymous family route/CSP checks confirm reload, not actual authenticated browser workflow. A failed apply attempts rollback only if known revisions and bytes remain and no fault requires review; never clear a backend fault. Existing Q20 acceptance and old rollback records remain intact. Use verify after successful apply; actual browser/valid URL/provider/native chat acceptance is still separate.

**Candidate only.** The new transaction is covered by pure and mocked operator tests; the existing real isolated systemd/TLS fixtures do not yet exercise the entire product migration. Do not mark as deployed. Require exact green CI and an operator maintenance window; capture the CSE receipt before restarting. No C009/C010 changes.

Rollback is conditional: an unavailable core or retained backend fault can prevent invariant verification and require operator review. A core restart clears in-memory metrics/cache; the pre-restart CSE report is retained. The candidate does not include a new native registry updater; the existing Q19 native updater is separate. No live migration or authenticated browser/provider acceptance has been performed.

Follow-up review: the existing compose file mounts the entire core-config directory, so atomic replacement is visible on the next core boot. A new live core gate nevertheless requires the actual rendered footer link, selected category membership and configured video engine inventory after restart, before nginx reload. The settings file reader follows the accepted Q17 ownership convention (the pinned container can own settings); all other manifests remain root-owned. Automatic rollback can check the same stopped core container identity and tolerate only the disappearance of its exact loopback listener, then restore the old settings. Unknown listener/configuration drift or a backend fault still requires review. This does not claim successful live rollback.

Quality CI now exercises the actual directory-bind-mounted settings transition on the *same* pinned disposable SearXNG container in network-none mode, using the existing atomic writer and Docker restart: old Q17/Q20 settings -> product footer settings -> exact prior bytes. It compares container/image/mount/env identity and full enabled engine/category inventory across both restarts, and checks presence then absence of the real rendered footer. This is stronger than booting two unrelated containers; still not a guest migration.

The complete migration orchestration now has temporary-file state-machine tests for apply/verify/rollback, failed new core boot with successful automatic restore, and unrelated-listener drift with review-required refusal. They run the actual transition, backup/load, atomic replacement and local URL grant contract; only host process/systemd and real core responses are substituted. The first failed apply receipt is saved separately as failure.json in its existing revision-specific private backup. A failed candidate is not reported as applied, even after successful rollback.

Lock review: the accepted C005 CLI wraps `verify` in its existing non-reentrant nonblocking operator flock. Product apply already holds that lock around its switch, so spawning the CLI there would necessarily refuse. The candidate now invokes the exact trusted accepted module's `verify()` function under the existing lock, checks its return code and receipt, and retains independent CLI verification outside the lock. The transaction fixture models a non-reentrant lock and rejects any nested CLI verification. No change to C005 source or lock policy. Explicit rollback after a separately interrupted apply with a non-running core can still require operator recovery because the initial trusted-candidate preflight expects the accepted runtime; the automatic rollback path retains its existing stopped-core identity checks.

Interrupted-apply recovery: explicit rollback now validates the exact accepted C005 installation/receipt, absence of stale units/guards/fault, and known backup bytes and runtime identity before restoring a stopped core. It does not execute external requests or permit arbitrary configuration drift; full accepted C005 verification runs after the old core is ready and before admission reopens. Both local and remote socket inventories must be active and enabled on normal preflight and final verify. New temporary-file regressions cover explicit stopped-core recovery, active-worker refusal, and disabled socket detection. Live guest recovery has not been exercised.

## Operator sequence after exact gate

Select the exact commit whose six-layer release gate passed, not an arbitrary branch tip. Use the existing separate candidate checkouts. The following snippets intentionally use REV as a placeholder for that reviewed pin; do not execute the placeholder. The Search step is the only production migration; choose an idle maintenance window. No noninteractive sudo assumption, no password in chat.

Search VM:

```sh
cd /opt/tethys-search-q &&
REV=REVIEWED_RELEASE_SHA &&
STATUS=$(sudo git status --porcelain --untracked-files=all) && test -z "$STATUS" &&
sudo git fetch origin c003-c008-product-completion &&
sudo git checkout --detach "$REV" &&
test "$(sudo git rev-parse HEAD)" = "$REV" &&
sudo /usr/bin/python3 -B scripts/c006_c007_product_migrate.py apply --revision "$REV"
```

Apply includes accepted baseline inspection, CSE receipt **before** restart, backups, exact pin transfer, migration and smoke. Only `product_runtime_ready_native_and_browser_review_pending` plus passing checks is accepted; return the sanitized JSON. On failure retain the receipt and do not retry an uncertain migration. Explicit recovery from known saved state is `sudo /usr/bin/python3 -B scripts/c006_c007_product_migrate.py rollback --revision "$REV"` from the exact reviewed candidate, with operator review for any retained fault or unrelated runtime drift. `verify` rechecks installed bytes, socket state and core/ingress gates without reapplying. Existing state bundles are not overwritten.

Core VM after successful Search acceptance:

```sh
cd /opt/tethys-search-native-q19 &&
REV=REVIEWED_RELEASE_SHA &&
STATUS=$(sudo git status --porcelain --untracked-files=all) && test -z "$STATUS" &&
sudo git fetch origin c003-c008-product-completion &&
sudo git checkout --detach "$REV" &&
test "$(sudo git rev-parse HEAD)" = "$REV" &&
sudo /usr/bin/python3 -B scripts/c006_c007_owui_product_check.py --revision "$REV"
```

This second step only tests the new generated native client in the existing Open WebUI namespace. No registry update, secret transfer or restart. The exact native CI artifact is available for reviewed import/update separately. Real chat and actual attachment use are still pending. Do not mark the product as fully accepted from this smoke alone.

Optional distinct thumbnail observation after the migration: `sudo /usr/bin/python3 -B scripts/c003_thumbnail_probe.py --revision "$REV"` from the same exact Search candidate. It performs two fixed public searches and one raster probe; absent engine samples or refusal are partial observations, not migration failures. No thumbnail HTTP route is enabled. C004 external router observation requires its own planned operator window. C009/C010 remain out of scope.

At 2026-12-11 review, the last fully verified exact release gate is `95de01254adf65e8285c2ae6495fe3278d3c7dc3` ([six layers passed](https://github.com/kotaru34/tethys-search/actions/runs/48883472864)). The subsequent HAR/resource measurement changes are candidates pending their own CI. Do not mix the later HEAD with that release result. No production deployment is claimed.
