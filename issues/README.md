# Jooya — Issue Registry

Cross-cutting AI anti-patterns: see
[docs/rules/shared-ai-architecture.md §8](../docs/rules/shared-ai-architecture.md#8-anti-patterns-to-watch-for-in-each-service)
(SAI-01..07). This folder contains only service-specific findings.

| ID | Status | Severity | Area | Summary |
|---|---|---|---|---|
| [AI-001](AI-001-missing-litellm-client.md) | Closed | High | AI | Missing LiteLLM OpenAI-compatible client configuration (SAI-01) |
| [AI-002](AI-002-missing-ai-fallback-configuration.md) | Closed | Medium | AI | Missing AI simple fallback configuration and circuit breaker (SAI-04) |
| [AI-003](AI-003-missing-prompts-and-eval-suite.md) | Closed | High | AI | Missing versioned prompts and evaluation suite in prompts/ (SAI-05) |
| [INFRA-001](INFRA-001-compose-missing-worker-services.md) | Closed | High | Infra | Compose stack omits worker and bot services (agent, apply, chat, browser) |
| [INFRA-002](INFRA-002-missing-worker-entrypoints-in-dockerfiles.md) | Closed | High | Infra | Missing worker entrypoint modules for container images in docker-bake.hcl |
| [K8S-001](K8S-001-cronjobs-reference-nonexistent-python-modules.md) | Closed | Critical | K8s | Kubernetes CronJobs reference nonexistent Python modules (`daily_hunt.py`, `veto_release_job.py`) |
| [K8S-002](K8S-002-httproute-missing-chat-webhook-routing.md) | Closed | High | K8s | HTTPRoute lacks routing rule for jooya-chat webhook gateway |
| [K8S-003](K8S-003-missing-servicemonitor-and-litellm-egress.md) | Closed | Medium | K8s | Helm chart missing ServiceMonitor and explicit LiteLLM network egress |
| [DB-001](DB-001-empty-alembic-migrations-and-runtime-create-all.md) | Closed | High | DB | Empty Alembic migrations directory and runtime schema creation |
| [ENV-001](ENV-001-missing-env-dev-and-pnpm-version-mismatch.md) | Closed | Medium | Env | Missing environment template and toolchain version mismatches |
| [FE-001](FE-001-broken-frontend-node-modules-vitest.md) | Closed | Medium | Frontend | Broken Vitest symlinks in frontend node modules |
