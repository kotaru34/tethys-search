# Trusted AI search without time quotas

Operator decision 2026-12-17: defer C012. Remove the artificial rolling AI request quotas rather than prompting Yuki to retry or wait.

- Gateway: authenticated AI clients no longer consume or receive the 6/user/minute or 24/global/minute quotas. The server-generated family identity namespace continues using its original independent rate pool. Cache, validated principal/role, one-use grants, profile admission and backend single-execution lane remain unchanged.
- AI ingress: remove the 12/minute total and user limits (including the shared burst) from the legacy AI search and both native model/consent routes. Leave the family rules, actual concurrent connection ceiling, TLS, IP ACL and body limits intact. External provider refusals, upstream cooldowns and real resource contention still apply.
- Native 0.9.1: same seven operations and argument schema; compact method guidance on query selection, reading sources only when needed, stopping when evidence suffices and avoiding unchanged retries or duplicate uploads. No extra LLM, mandatory verification cycle or artificial per-chat call budget. No C012/provider changes.

## Deployment

Candidate only until exact CI and live receipt pass. Run on Search in the existing separate clean candidate checkout, pinned to the reviewed revision:
```bash
cd /opt/tethys-search-q
REV=<reviewed-commit>
sudo git fetch origin yuki-search-no-rate-limit
sudo git checkout --detach "$REV"
sudo python3 -B scripts/c008_ai_rate_migrate.py apply --revision "$REV"
```
The transaction refuses drift from the accepted 5320c38d receipt and seal, backs up exact files, quiesces the existing gateway and transport, updates only their pins/manifests and dedicated nginx config, validates and reloads that nginx master, checks both authenticated AI paths with 32 deliberately invalid requests (no provider traffic), verifies family negative gates and unchanged runtime invariants. It restores known before bytes and pins on failure; manual rollback uses the same script and revision with action `rollback`. A successful receipt is `ai_rate_quotas_removed`. No changes to the router, SearXNG, C005, inference or memory. No live evidence claimed before operator receipt.

The existing 0.9.0 native client remains compatible with the new backend. Optionally replace its same-ID Workspace tool using the generated 0.9.1 Python artifact, preserving a copy of the current registered source. Do not add a duplicate tool.
