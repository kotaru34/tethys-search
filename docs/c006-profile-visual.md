# Reverse image profile parity

Operator scope correction: attached PDF parsing/OCR is local computation, not a network-profile capability. Keep existing PDF behavior; remove PDF from Private/Tor parity planning. Retrieval of a remote PDF, if supported in future, belongs to fetch. No new PDF feature requested. Reverse-image parity is the next actual networking task. Initial candidate adapts existing C006 fixed-endpoint POST and raster URL acquisition to a trusted worker profile and Tor SOCKS envelope; preserves Standard protocol compatibility, restricts nonstandard providers to already admitted trace.moe/Yandex/IQDB, and keeps public gateway/root operator Standard-only until scoped lifecycle and integration tests. No live upload or deployment.

## Design

The existing C006 worker uses C005 Transport for fixed-endpoint HTTP POST and public image acquisition. C005 already implements pinned DNS, IPv4 socket and Tor SOCKS RESOLVE/CONNECT. The next root operator step must select the existing per-profile account and network namespace, bind Tor to the configured transit SOCKS address (never model input), and verify the current runtime seal before and after the network job. The existing offline sanitizer stays independent of network profile. Attachment and URL grants must be bound to the selected profile, with family browser behavior preserved. Only then enable the gateway and client capability. Candidate tests currently exercise loopback fixtures, not a real provider or network namespace. A selected external provider receives the sanitized image regardless of profile; the route changes, not the data disclosed to that provider.

## Scoped worker candidate

Root wrapper uses existing C005 account and global lock, C004 namespace path and exact SOCKS transit endpoint. The worker independently compares its network namespace inode against the root-supplied value before constructing Transport. Separate visual_profiles admission must be a subset of fetch_profiles. Existing endpoint admission, image normalization and one-provider semantics retained. This helper is not yet wired to public operation dispatch; no server changes.

## Gateway candidate

Local consent and model roles use the same selected-profile principal for images, with per-profile one-use attachment and URL grants. Gateway and root backend enforce the configured visual_profiles list, then the root operator uses the scoped worker for both acquisition and provider upload. Existing PDF behavior remains out of scope. Native client and installation transition remain pending. No new admission in current production.

## Native candidate

C006 native profile visual candidate 0.8.0: existing remote consent methods receive selected profile for add/grant/remove and URL grants, native and harness forward reverse_image through the existing function, client rejects cross-profile results; image cache already includes profile. PDF behavior unchanged. Current Search production 8f3f788. Migration and live provider acceptance still pending.

## Activation candidate

C006 0.8.0 activation candidate: revision-only migration from accepted C007 8f3f788, retains C004 settings, C005 pin, seal and ingress, extends root-owned admission to visual_profiles. Runs six fixed public URL visual trials (three already admitted providers, each profile once) through local Private and real TLS Tor; validates profile/provenance and requires actual provider response evidence per profile, reports content separately and rolls back on contract/runtime gate failure. Separate image attachment vault lifecycle checks; actual attached-image upload not yet observed live in these profiles. All six CI layers passed at c19b31f5 before native/activation additions. Exact candidate CI required before apply.
