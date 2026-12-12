# Restricted profile gateway candidate

The exact product gate for b1920ea passed (48913111613). The upstream
review and 11/11 XFRM CI checks are recorded in c004-profile-review.md.

The model role can execute restricted Private/Tor text search through the
same gateway and root operator. Admission is opt-in in the existing
root-owned gateway configuration, using an explicit profile list and a
local runtime SHA-256 seal. Absent configuration retains existing behavior.
The root operator verifies the local runtime before and after the request;
a changed boot, worker, namespace, address, route or scoped nft table
invalidates the seal. The seal is not a router outage observation; never
publish it or its constituent data. Restart review is intentional until
lifecycle acceptance. Existing production config must not be modified
until the migration has passed exact CI and the operator has reviewed it.

The restricted operations use the existing shared execution quota, no
cache, one fixed selected worker and response profile checks both at the
gateway and in the client. Family browser and attachment consent remain
Standard. Native builder version 0.6.0 permits the search operation to
reach the server; unsupported operations return a profile-specific error.
The deployed 0.5.0 registry checker remains intentionally pinned for the
existing acceptance baseline. Update the migration and registry verification
together for 0.6.0 deployment.

Next: build a revision-pinned migration from accepted ef8e35e, recheck
guest baseline and actual installed worker settings, generate a local
seal under the existing operator lock, stage config and service updates,
test fixed public search and denied operations with rollback. Dedicated
onion index policy, fetch, and lifecycle verification are separate.
