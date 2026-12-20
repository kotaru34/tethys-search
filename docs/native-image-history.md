# C011 — native image history (0.9.2)

2026-12-20: operator observed `attachment_required` after requesting
anime-scene recognition of an image sent in a previous message.
The 0.9.1 adapter explicitly uses only the latest user turn. This is
a client-side selection problem, not a Search VM failure.

The 0.9.2 native candidate keeps the existing seven functions and profiles.
For saved chats, the trusted Open WebUI `user_message_id` anchors an
owner-filtered history lookup and parentId walk. It does not use the global
currentId, sibling branches, other chats, aggregate knowledge files, model
file identifiers, or raw paths. This works even when context compaction or
deferred-schema execution removed old image parts from the inference payload.
Temporary/API chats use their injected user messages instead. Earlier files
are resolved by owner in the existing local upload storage. PDF behavior,
explicit public image URL input, one-image consent, and cleanup are unchanged.

If only one compatible image exists, omit the index. Otherwise the tool
returns up to 64 newest-first choices with 1-based index, user_turns_ago,
image_in_turn and optional filename, without reading ordinary image files
or uploading anything before selection. If older choices are omitted the
result explicitly flags it. Invalid selections report invalid_request,
ambiguous selections report ambiguous. No guessing or repeated upload.
No change to the deployed Search VM, rate quotas, providers, transport,
model/tool bindings or other tools.

Source compatibility inspected against Open WebUI v0.14.0
(`f8e9e6cef585b4bb83029d717ac4bef47ddb2a28`):
[Chats owner/history and message rows](https://github.com/open-webui/open-webui/blob/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28/backend/open_webui/models/chats.py),
[native tool-loop injected messages](https://github.com/open-webui/open-webui/blob/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28/backend/open_webui/utils/middleware.py),
[normal tool update API](https://github.com/open-webui/open-webui/blob/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28/backend/open_webui/routers/tools.py).
Offline generated-artifact fixtures verify prior-turn transfer, compacted
payload, branch/owner isolation, precise statuses, one-time attachment
lifecycle and no upload before selection. They do not prove live provider
availability or actual registry activation.

## Activation and rollback

After exact candidate CI passes, build the simple artifact and update the
existing same-ID Workspace tool; do not install a second tool. Alternatively,
on the Core host use `python3 scripts/update_owui_simple_tool.py` from the
exact candidate checkout. It uses only Open WebUI's loopback port 3000
(`--port` if different), verifies v0.14.0 and the existing 0.9.x seven-function
tool, authenticates with the operator's token or interactive credentials,
saves a private rollback copy, uses the ordinary authenticated update API,
and checks the resulting stored source, seven specs and grants. No new
dependencies, SQL writes, credentials in argv, network-policy changes or
restart. The API verification has fixture coverage, not live-host evidence.
If verification fails, inspect the existing tool version history or restore
the private pre-update source in the Workspace tool editor. Do not retry
blindly or modify live DB directly.

After update, in the original chat ask for the earlier image again (without
reattaching it). If several appear, verify selection is of the intended
image. Confirm a single provider operation or a meaningful provider error,
not attachment_required. This is the live acceptance gate.
