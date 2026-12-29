# Missing AI Simple Fallback Configuration and Circuit Breaker

**Status:** Closed. Without a model the letter made from the person's facts stays as it is and the page says so. There is no fallback switch: matching never needs a model.

**Severity:** Medium
**Area:** AI
**SAI reference:** SAI-04

**Evidence:**
- [compose.yaml](../compose.yaml#L38-L41)
- [deploy/helm/jooya/templates/configmap.yaml](../deploy/helm/jooya/templates/configmap.yaml#L7-L17)

**Description:**
**SAI-04 (see shared-ai-architecture.md §8):** The service lacks wiring for the mandatory `AI_SIMPLE_FALLBACK` environment variable and does not define a formal fallback circuit breaker. Although deterministic fallback logic exists in the codebase (`explainer.py` for keyword scoring, `compiler.py` for template-based cover letter compilation), it is not wrapped as a documented fallback path triggered when LiteLLM is unreachable or returns 5xx errors.

**Impact:**
When the shared AI substrate experiences network partitions or high latency, the application has no standardized fallback toggle or exception handler to degrade safely into heuristic mode.

**Remediation:**
Wire `AI_SIMPLE_FALLBACK=true` into settings, Compose, and Helm ConfigMaps. In AI invocation call sites, instantiate an OpenAI-compatible client with `LITELLM_BASE_URL` / `LITELLM_API_KEY` and call `chat-default`; on timeout or error, fall back gracefully to the deterministic `FactLockCompiler` and `compute_match_rationale` routines.

**Related:**
- [docs/rules/shared-ai-architecture.md §4, §5, §8](../docs/rules/shared-ai-architecture.md#4-client-conventions-every-service-must-follow)
- [AI-001](../issues/AI-001-missing-litellm-client.md)
