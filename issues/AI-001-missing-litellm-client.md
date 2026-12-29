# Missing LiteLLM OpenAI-Compatible Client Configuration

**Status:** Closed. Core calls the models. `jooya_api.ai` asks Core's AI routes; Jooya holds no provider key and has no LiteLLM client of its own.

**Severity:** High
**Area:** AI
**SAI reference:** SAI-01

**Evidence:**
- [apps/api/pyproject.toml](../apps/api/pyproject.toml#L6-L18)
- [apps/agent/src/jooya_agent/matching/explainer.py](../apps/agent/src/jooya_agent/matching/explainer.py#L4-L71)
- [apps/apply/src/jooya_apply/fact_lock/compiler.py](../apps/apply/src/jooya_apply/fact_lock/compiler.py#L18-L100)

**Description:**
**SAI-01 (see shared-ai-architecture.md §8):** Jooya does not instantiate an OpenAI-compatible client library (e.g., `openai`, `httpx`, or `pydantic-ai`) and does not read standard `LITELLM_BASE_URL` or `LITELLM_API_KEY` environment variables. All opportunity matching and cover letter compilation logic is currently executed using purely heuristic string overlap and templates.

**Impact:**
The service cannot invoke the shared LiteLLM gateway or utilize in-country or proxied language models for intelligent reasoning, semantic opportunity matching, or personalized application drafting as specified in `docs/spec.md`.

**Remediation:**
Add `openai>=1.50.0` or `httpx` to dependencies. In application configuration, declare `LITELLM_BASE_URL` and `LITELLM_API_KEY`. Instantiate an OpenAI-compatible client with `LITELLM_BASE_URL` / `LITELLM_API_KEY` and call `chat-default` for opportunity match explanations and fact-locked cover letter generation.

**Related:**
- [docs/rules/shared-ai-architecture.md §4, §5, §8](../docs/rules/shared-ai-architecture.md#4-client-conventions-every-service-must-follow)
- [AI-002](../issues/AI-002-missing-ai-fallback-configuration.md)
- [AI-003](../issues/AI-003-missing-prompts-and-eval-suite.md)
