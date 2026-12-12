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

## Live acceptance and targeted follow-up

2026-12-12 live C006ProfileVisual 5320c38d: 15/15 required checks true, profile_visual_ready_provider_review. Private IQDB 3 results/18018 ms; Tor IQDB 3/26073 ms; Private trace.moe 3/13284 ms; Tor trace.moe provider HTTP 403/19516 ms. Both Yandex trials stopped at Wikimedia image acquisition, not provider upload (7681/8403 ms). Both attachment lifecycle checks and profile isolation passed. Production Search 5320c38d; native 0.8.0 artifact 16596101202 from exact CI 48926000559 success; actual Core import not yet confirmed. Follow-up operator-only attachment trial uses the original Flickr URL for the same licensed Nalgene photo (Olgierd, CC BY 2.0; https://commons.wikimedia.org/wiki/File:Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg). Acquire within each selected namespace, then actual attachment add/grant/Yandex execute/remove via local Private and TLS Tor. One upload per profile only if acquisition succeeds; no repeat of trace.moe refusal. No installed revision or configuration changes. Native source remains 0.8.0.
The follow-up distinguishes source HTTP status from provider HTTP status, records content separately from provider contact, and validates the accepted runtime/receipt before and after the probes. The Flickr source is documented by the Commons file record (CC BY 2.0); sanitization removes metadata and re-encodes before submission. Actual Flickr reachability from these two profiles remains unverified.

## Live attachment follow-up

2026-12-12 C006ProfileVisualFollowup, candidate 49f99f324ea965e9e93dd51e6dedda720b64be47, installed 5320c38dd47a165ac7983edc4df896b115580883: status profile_visual_attachment_ready; all three required checks true. Both profiles acquired the alternate public Flickr fixture (HTTP 200, 288064 bytes each) and completed actual image attachment add, one-use grant, Yandex execution and removal. Private 16345 ms, Tor 22101 ms; both partial, provider HTTP 200, 3 matches and 3 source references each, content/provenance observed. Prior IQDB successes in both profiles and Private trace.moe success stand; Tor trace.moe HTTP 403 remains an external provider limitation, cause not established, no equivalent retry planned. The original Wikimedia URL acquisition failure is separate. Partial visual results do not prove exact identity or result relevance. Exact follow-up CI 48926933490 passed. Production Search remains 5320c38d; native 0.8.0 artifact 16596101202 from release CI 48926000559. Current registered 0.8.0 chat use not yet observed. No additional Search migration needed for this acceptance.
