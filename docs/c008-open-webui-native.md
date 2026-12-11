# C008OW — Native Open WebUI Tool candidate

Date: 2026-12-10 Europe/Berlin. Runtime code pin:
`f715d04d3460b1fc76609f1b40d54e3e7cc0692f`. Operator clarified that the primary Yuki integration should
be native Open WebUI (not shell-toolkit); MCP may be a later independent
client. Previous C008Y workstation attempt at 43b956f failed with
search_export_failed_check_existing_ssh_sudo before AI-host install.
Exact old failure cause unavailable; do not retry that historical
shell-toolkit workflow.

All accepted Search VM pins remain unchanged:
C005 adcd6be9f94a769874615bc0720a886d76264f90,
evidence b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193,
transport 317d8e3afda30cc84d63066b1d4da2f4bd2940d7.
No inference, Caddy, firewall, tunnel or existing-tool changes.

## Research / compatibility

Operator previously reported Open WebUI 0.13.4, Docker open-webui,
native function calling and local data volume at /app/backend/data.
Actual live version and runtime namespace must still be verified.
Inspected the v0.13.4 upstream source, not only current documentation:

- https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/utils/tools.py
  (pure schema conversion and reserved argument filtering, collision
  handling, native tool adapter).
- https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/utils/plugin.py
  (single Python module, top-level frontmatter, Tools class).
- https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/models/files.py
  (async Files.get_file_by_id_and_user_id).
- https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/routers/files.py
  (original file access; owner or explicit ACL).
- https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/models/tools.py
  and https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/components/workspace/Tools.svelte
  (ToolForm and actual JSON array import).
- https://docs.openwebui.com/features/extensibility/plugin/development/reserved-args/
  (PDF/file IDs vs inline image data URLs in messages).
- https://docs.openwebui.com/features/extensibility/plugin/development/events/
  (native status and source events).
- https://docs.openwebui.com/features/extensibility/plugin/tools/
  (per-model tool attachment; builtin web search also uses search_web).
- https://docs.openwebui.com/features/extensibility/mcp/
  (MCP lacks the direct native reserved attachment arguments).
No assumption that main-branch features apply to every installed version.
MCP would need a separate attachment access mechanism; native single-file
tool uses the existing runtime and no additional daemon.

## Implementation

scripts/build_owui_tool.py deterministically combines the reviewed
shared client/quality/harness modules and deploy/open-webui/native_adapter.py
into one ordinary Python file and ToolForm JSON array. No remote code
download at tool execution, extra packages, account or LLM; existing
Open WebUI Python process runs the tool. No secret in generated code or
import JSON. One async search_web method with five operations, 14
model-visible fields (including optional 1-based compatible attachment
index). Reserved arguments are injected by Open WebUI; user/chat IDs
hashed before transport. No Bash or path parameter available to model.
Shared Q10 exact result budgets, finite TLS timeouts and in-process
request pacing. Blocking transport/file reads offloaded to asyncio.to_thread.
Private/Tor return explicit blocked before credentials/attachments.

PDF: resolve only supplied context file IDs through async owner-filtered
database lookup, then bounded local uploads directory read. Supports local
storage only, not shared knowledge/remote object storage. Reject outside
paths; ignore claimed paths in attachment metadata. Reverse image:
use latest user message data:image JPEG/PNG/WebP Base64 or selected
eligible owned file. No remote image fetch. Ambiguous selections return
count rather than auto-select. An intentionally requested reverse_image
operation authorizes the existing Yandex/trace.moe upload; no repeated
consent prompt. Provider or parsing failures remain structured; no retry.
No image re-upload in smoke. Real inline image availability depends on
Open WebUI/model's current message preparation and must be tested in chat.
Source events bounded to eight genuine URL/text passages; no fabricated
passage or remote image embed. Native event failure does not invalidate
search. No modification of other Open WebUI tools or model settings.

## One workstation setup

Use the existing local tethys-search-yuki checkout from the failed
C008Y attempt. Run from that directory in an interactive Linux/WSL
terminal with the same two known SSH targets:

```bash
REV=f715d04d3460b1fc76609f1b40d54e3e7cc0692f
git fetch origin c006-c007-evidence &&
git checkout --detach "$REV" &&
test "$(git rev-parse HEAD)" = "$REV" &&
python3 scripts/c006_c007_owui_setup.py \
  --revision "$REV" \
  --search-ssh SEARCH_ADMIN_SSH \
  --ai-ssh AI_ADMIN_SSH \
  --container open-webui
```

Replace placeholders with existing SSH aliases/addresses; no new
server-to-server route. Uses ordinary interactive SSH and sudo via
TTY (not BatchMode or sudo -n); existing known host keys required.
Root or existing interactive sudo on both hosts. Workstation creates
a private temporary directory; per-host private mktemp directories
hold non-secret scripts and the bounded connection bundle only for
the transfer. Source exporter writes operator-owned mode 0600 file,
never stdout. Secrets travel via SCP through the workstation, not
in argv or chat; temporary data cleaned on normal completion/failure.
Abnormal interruption or failed SSH cleanup may retain a private
temporary bundle; inspect cleanup receipt, don't publish contents.
No passwords printed or requested in chat. Export failures now have
safe stage/file-class error codes. No sudo policy changes.

AI installer verifies running container and existing writable
/app/backend/data mount, then runs generated native code from the actual
container namespace. Private HTTPS with existing CA/IP validation;
actual Q10 text/image/video/lookup/fetch and synthetic PDF roundtrip.
No live provider image upload, no actual chat/model invocation, no
Open WebUI DB write or restart. On success atomically publishes
/app/backend/data/tethys-search/{client.json,ca.pem,model.secret,consent.secret}
with private modes. Existing identical config can be re-smoked; mismatched
config refused, no overwrite. Failure removes staged config. No extra
host packages. Expected container receipt owui_client_ready or
owui_client_ready_media_review; final workstation receipt
owui_workstation_ready. If either fails, send all sanitized JSON
receipts, not temporary connection files.

## Native UI registration after successful container smoke

The workstation writes owui-import/tethys_search.json, without secrets.
As the Open WebUI admin, Workspace -> Tools -> Import that JSON file.
Review/accept the ordinary tool code warning. Verify new tool name
Tethys Search and id tethys_search. Do not overwrite an existing
same-ID tool; review if present. In Workspace -> Models -> Yuki -> Tools,
select Tethys Search and save; Native function calling remains on.
Disable only the built-in Web Search for the model/chat (its own
search_web collides); leave unrelated MCP, memory, knowledge and other
tools untouched. For the first chat test, the built-in Web Search
toggle should be off. This is native function calling, not the
built-in Web Search UI button and not a shell command. No direct
database mutations performed by our installer.

Test in a new chat:
1. Ask for the official FRRouting BGP documentation, actual current
   search with linked sources; check native tool call and source events.
2. Ask for FreeBSD short sourced lookup, then read one RFC page.
3. Attach a harmless PDF and request a summary using search_web pdf.
4. Attach one public/appropriate photo and explicitly request reverse
   image search, e.g. similar images or anime scene. No need for
   separate confirmation prompt. Distinguish references from identity.
5. Ask for Private or Tor only to verify blocked, not automatic fallback.
Send compact tool statuses/observations, no raw private content.
Keep tool access restricted to the intended Open WebUI account/group.

Rollback: disable/remove only the new Tethys Search tool from model
and Workspace. Existing config is harmless unused; if removing it
explicitly, delete only /app/backend/data/tethys-search after checking
the path inside the container. No Search VM rollback needed.

## CI / limitations

At exact code pin:
[Native CI](https://github.com/kotaru34/tethys-search/actions/runs/48431311666)
passed 12 adapter/installer tests, real pure schema conversion using
v0.13.4 upstream functions and exact upstream Pydantic/LangChain
versions (one function, fourteen model fields), and generated the
import artifact. This tests schema code, not actual running UI loader.
[Offline regression](https://github.com/kotaru34/tethys-search/actions/runs/48431311370)
passed. [Full evidence lifecycle](https://github.com/kotaru34/tethys-search/actions/runs/48431311319)
unit tests, isolated worker, Unix peer IPC and unit validation passed;
TLS/lifecycle still running when checkpoint recorded. Require green
before applying. No live container or native Yuki chat receipt yet.
Q11 extra categories, Google Lens, browser reverse-image UI/thumbnail
privacy and actual Private/Tor external acceptance remain separate
work. No provider search implementation or accepted server changed.

## Product branch native smoke

The product build retains one native `search_web` function and 18 model-visible fields; explicit public image URL input uses its existing url field, never an arbitrary attachment path. The current native smoke now uses the earlier Q19 attributed-excerpt rule for ambiguous lookup results and adds a deliberately denied loopback image URL grant (no image fetch/upload). This distinguishes a working new consent route from an old transport. Native adapter regression verifies explicit URL selection does not access attachment storage, and rejects mixing an explicit URL with attachment_index. The existing native import package can be built in CI; registry-update transaction integration and actual Core smoke remain separate and unverified.

## Existing-client product check (no registry mutation)

After Search product deployment, run `sudo python3 -B scripts/c006_c007_owui_product_check.py --revision <reviewed SHA>` from the Core native candidate checkout. It requires the exact clean revision, existing running open-webui container and private existing client files, reuses the configured CA and credentials entirely inside that container, and runs the generated product tool with fixed public smoke. It does not import any tool into Workspace, re-export credentials, edit the existing client directory or DB, restart services, upload a real image, or change models. The sanitized receipt includes only recognized checks, statuses, counts and timings. If the check passes, the generated import artifact is ready for separately reviewed native registry update; do not infer actual registry/chat acceptance from this check. Existing registry updater remains separate. Live Core execution is pending.

Version check follows the pinned [v0.13.4 Dockerfile](https://github.com/open-webui/open-webui/blob/v0.13.4/Dockerfile) and [env.py](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/env.py): source-mode containers copy `/app/package.json` and backend source rather than necessarily installing the application as a wheel. Read the bounded package metadata directly, falling back to distribution metadata only if absent. No app import or DB initialization is needed for version detection.

## Active handoff — existing registered tool, 2026-12-12

The deployed Search and Core-smoked revision is `95de01254adf65e8285c2ae6495fe3278d3c7dc3`; the exact [native CI artifact](https://github.com/kotaru34/tethys-search/actions/runs/48883472864/artifacts/16571849739) is available (artifact name tethys-search-native). Use the generated tethys_search.py, whose raw source SHA-256 must equal `51440c7a8d1393671d662b2c57d3beaa1b5e51c134c25bedac169ca4999196c4`, matching the live Core check. No later thumbnail candidate is needed.

Use the supported admin Workspace editor to update the existing `tethys_search` record. Export just that tool locally first as backup, then edit its Python source in place, retaining name, ID, metadata description, access grants and Yuki model selection. Use commit message `C008 product 95de012`. Do not delete/recreate the tool or import a duplicate: pinned [Tools.svelte](https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/components/workspace/Tools.svelte) imports via createNewTool. Pinned [EditTool.svelte](https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/components/workspace/Tools/EditTool.svelte) and [tools router](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/routers/tools.py) use the ordinary update endpoint, authorization, module loading, native specs and module-cache refresh. [ToolHistory.svelte](https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/components/workspace/Tools/ToolHistory.svelte) supports selecting a previous version and Set as Production for rollback; keep local export as backup. The editor/loader may format source, so do not equate stored source byte hash with raw artifact hash. No direct registry updater execution or new credential transfer. Existing registered tool update remains operator-pending.

After Save, start a new Yuki chat with Tethys Search selected and built-in Web Search off. First test explicitly request `search_web` quick_lookup (FreeBSD, wiki, fetch_top=0), then a harmless single-page PDF attachment via `pdf`, then a user-selected public image using `reverse_image`, mode visual_similarity, max_results=3. Separately test a public HTTPS image URL without query/fragment (not a thumbnail CDN URL). For anime use anime_scene, for illustration artwork; no duplicate uploads or automatic provider switching. Report only compact status, counts, source attribution and attachment behavior. A model narrative without observed tool call does not establish integration. Keep Private/Tor denied, no change to unrelated settings. Stop on failure and diagnose the actual tool receipt rather than retrying. Browser thumbnail proxy deferred; no Search migration needed.
