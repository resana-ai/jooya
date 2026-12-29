# Compose Stack Omits Worker and Bot Services

**Status:** Closed. `compose.yaml` starts api, chat, agent, apply, relay, consumer and web.

**Severity:** High
**Area:** Infra

**Evidence:**
- [compose.yaml](../compose.yaml#L1-L65)

**Description:**
`compose.yaml` only defines `postgres`, `valkey`, `api`, and `web`. The four backend microservice worker apps (`jooya-agent`, `jooya-apply`, `jooya-chat`, `jooya-browser`) described in the architecture documentation are omitted from the local docker compose setup.

**Impact:**
Developers cannot run the complete Jooya product locally on a laptop as mandated by Handbook §10.5. Daily hunt scheduling, Telegram/Bale chat webhooks, veto queue release, and Playwright form execution cannot be tested in an integrated local environment.

**Remediation:**
Add service definitions in `compose.yaml` for:
- `chat`: building `deploy/docker/python.Dockerfile` with `APP=chat` and exposing port `8001`.
- `agent`: building `deploy/docker/python.Dockerfile` with `APP=agent`.
- `apply`: building `deploy/docker/python.Dockerfile` with `APP=apply`.
- `browser`: building `deploy/docker/python.Dockerfile` with `APP=browser`.

**Related:**
- [docs/rules/engineering-handbook.md §10.5](../docs/rules/engineering-handbook.md#105-composeyaml---the-whole-product-on-a-laptop)
- [INFRA-002](../issues/INFRA-002-missing-worker-entrypoints-in-dockerfiles.md)
