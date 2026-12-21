# C011 — Community native source pin

The Community overlay checks both native read ACL and exact
`TETHYS_COMMUNITY_SEARCH_NATIVE_SHA256` for non-admin discovery and invocation.
Updating a native tool without updating this environment pin makes it absent
from ordinary chat, even when its grants and model binding stay correct.
The 0.9.2 updater previously missed that requirement.

## Restore an already-updated native tool

Use the reviewed, revision-pinned Search checkout on the Core Docker host:

```bash
python3 scripts/sync_owui_community_hash.py
```

This needs the existing local Docker operator access, not an Open WebUI
password. It verifies the actual installed tool source against the generated
artifact AST (only formatting differences permitted), active status and the
seven expected specifications. It computes the digest of the *stored* source,
not the generated file. Unreviewed code is refused.

It uses the local Docker Engine API with the inspected container configuration,
immutable image ID, exact host config and the one modified environment variable.
Only a manual single-bridge container with existing persistent data and
known restart policy is supported; other configurations fail preflight.
A stopped replacement is created and its mounts, image and configuration
compared BEFORE stopping the original. No volume or database migration.
On successful startup, the tool/grants and actual Community policy predicate
are checked. The old container is kept stopped; failed activation restores the
original container. Credentials and private settings remain local and are not
printed. If Docker normalizes an unsupported config differently, the script
refuses rather than guessing.

The resulting receipt proves the local pin/policy and container checks, not a
real ordinary-user search. Test one ordinary-user chat after the receipt.
Avoid editing the tool during the short activation. A host/API/Docker
interruption during replacement may require manual recovery.

## Subsequent upgrades

Use the normal native updater with `--sync-community` on this deployment.
It verifies the registration and then synchronizes the reviewed stored
source and performs the same container rotation. The local Community
deployment fails preflight without this flag instead of silently stranding
ordinary users. This entails a brief WebUI interruption whenever the digest
changes; no change to the Search VM, inference backend, tool bindings,
access grants or provider policy. If the pin is already current the sync is
a no-op. A UI-only manual source edit still requires the separate sync.

If the live receipt fails, do not bypass the pin or add public/write grants.
The stopped rollback container still has the old environment. If the old
native tool source is needed, restore the corresponding source from the
normal tool history; rollback of the WebUI container does not roll back
the shared PostgreSQL tool record.
