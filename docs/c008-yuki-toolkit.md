> **Superseded as primary integration (2026-12-10):** The operator's C008Y export failed before AI host setup and the preferred integration is native Open WebUI. Use [C008OW runbook](c008-open-webui-native.md). Keep this shell client as reusable fallback/library; do not rerun this historical setup for Yuki.

# C008Y — Yuki client toolkit candidate

Date: 2026-12-09. Operator reported successful manual browser text,
image and video searches on the promoted Q10 installation. This adds
qualitative browser acceptance, not packet/privacy verification.

Client code pin: 43b956f8d78887c2a26fb5ee2cc20ab05d1366dd. Server remains at the accepted C008Q4e
pins: C005 adcd6be9f94a769874615bc0720a886d76264f90, evidence
b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193, transport
317d8e3afda30cc84d63066b1d4da2f4bd2940d7. No server update is required.

## Why this integration shape

The operator already uses a host shell-toolkit with AGENTS.md,
registry.json and skill/schema/CLI directories. The current native
harness implementation, registry schema and container namespace have
not been inspected in this task. Do not invent a registration API or
overwrite the registry, stickers or other existing tools. Prepare the
same shell toolkit format and a native OpenAI-compatible function
adapter; choose exact native registration once the live context is
known. No new MCP server, listener, database, LLM or privilege layer.

Open WebUI's current documentation distinguishes local Python Tools
(which may receive reserved __user__, __metadata__, __files__ arguments)
from external MCP Tools (which do not receive those reserved values):
- https://docs.openwebui.com/features/extensibility/plugin/tools/development/
- https://docs.openwebui.com/features/extensibility/plugin/development/reserved-args/
- https://docs.openwebui.com/features/extensibility/mcp/
This is a reason to use the existing trusted harness for attachment
selection and context, not an assertion that the installed Yuki
harness uses these APIs. No Open WebUI plugin was installed.

## Code

- src/tethys_remote/search_web.py: single function schema for the five
  existing operations. Validate operation-specific args before sending
  attachments; exact server result count (default 5), no double Q10
  reranking, quick_lookup fetch_top=0 default. Preserve distinct video
  page references, unverified visual/market identity and status.
- client.py: shared per-client in-memory token bucket (burst 2, one
  token per 5.1 s) across model and attachment calls, compatible with
  existing ingress 12/min; no retries. Not a cross-process scheduler;
  concurrent callers can still receive rate_limited.
- harness.py: Context supplied by host with current user/chat and
  selected attachment bytes. Stable hashed transport IDs, no new
  identities per request, reject ambiguous multiple eligible files
  and model-supplied paths. tool_message maps an OpenAI tool_call to
  one tool-role message with the same tool_call_id. Existing harness
  owns conversation loop and actual selected-file access.
- toolkit.py and deploy/yuki/search: standalone stdlib-only CLI,
  SKILL.md, generated schema.json, registration fragment. No
  raw credentials or attachment IDs in model-facing schema. Intentional
  reverse image search uses existing provider authorization; ordinary
  PDF stays internal. Existing Yandex/trace.moe admitted; Lens not.
- Workstation setup: one SSH-mediated export from Search VM, then
  independent SSH to AI host. Existing admin identities/host keys,
  IPv4 only, no server-server SSH and no sudo/firewall changes.
  Transfer CA, two existing role passwords, endpoint and package in
  process memory; no credential files on workstation, no credentials
  in argv, terminal receipt or repository. Basic hygiene, not defense
  against trusted Yuki/root. No personal provider account.

## Run on operator workstation only

Use a fresh local checkout (or an existing clean checkout pinned to
the same revision). Substitute the actual existing SSH targets for
the two hosts; do not create a new SSH route or weaken sudo. Select
the account that already owns the toolkit. Python 3 and Git/OpenSSH
are required on the workstation. Linux/WSL example:

```bash
git clone --single-branch --branch c006-c007-evidence https://github.com/kotaru34/tethys-search.git tethys-search-yuki &&
cd tethys-search-yuki &&
git checkout --detach 43b956f8d78887c2a26fb5ee2cc20ab05d1366dd &&
python3 scripts/c006_c007_yuki_setup.py --revision 43b956f8d78887c2a26fb5ee2cc20ab05d1366dd --search-ssh SEARCH_ADMIN_SSH --ai-ssh AI_ADMIN_SSH --toolkit-user TOOLKIT_USER
```

SSH uses BatchMode=yes and StrictHostKeyChecking=yes. The remote
account must already be root or have noninteractive sudo for the
commands; if not, the script returns an explicit failure, without
changing sudo policy or asking for secrets. Do not run the export
program directly into a terminal/chat. The client can be distributed
later using the operator's usual authenticated laptop transfers if
the existing admin sessions are interactive-only.

The installer verifies the AI host route source matches the current
Search VM ingress configuration, installs only into a new
~/tethys-toolkit/search and ~/.config/tethys-search/q10-client,
stages code/config, then runs the actual client smoke as the existing
toolkit account. Uses no new users or services on the AI host.
Existing destination is not overwritten; exact same installed code
can be re-smoked. Existing legacy config and toolkit registry are
not modified. Registry receipt contains only structural summary.
Ordinary code readable; password/config files mode 0600, config
directory 0700. Smoke failure removes staged tool and config;
newly created empty config parents may remain. No production server
restart, no search VM mutation.

Six actual model requests at most: Tech Q10 English, Images, Video,
Fetch RFC2606, Quick Lookup FreeBSD without fetch, synthetic one-page
PDF roundtrip; also local Private/Tor refusal and visual upload without
intent refusal. No external image upload in smoke, because provider
acceptance already exists and there is no need to re-upload merely to
test connectivity. Report counts/status/time only. Core tests must
pass; temporary media provider failures yield
ai_toolkit_ready_media_review rather than hide them. Expected status
ai_toolkit_ready; native_harness_registration=pending. Actual AI host
execution identity is tested; if real harness is containerized, its
network namespace and mounting still need direct acceptance.

## CI

[Dedicated client workflow](https://github.com/kotaru34/tethys-search/actions/runs/48427143844):
17 new deterministic tests, 14 existing search quality/client tests,
real Linux user import/install/failure cleanup/idempotence fixture
using simulated network. [Full evidence lifecycle regression](https://github.com/kotaru34/tethys-search/actions/runs/48427143358)
and [offline suite](https://github.com/kotaru34/tethys-search/actions/runs/48427143341)
passed at the exact client revision. No live AI-host setup has been
performed by the agent. Actual toolkit registry/native harness binding
and real reverse-image call from Yuki remain pending.

## After receipt

Review registry shape and the actual host/harness integration. Add
one search_web registration without changing unrelated tools, then
test native tool calling and one actual intended attachment.
Keep this client revision stable while Q11 server candidates are
tested independently. Do not reapply Q10 or use historical direct
server-to-server AI acceptance scripts.
