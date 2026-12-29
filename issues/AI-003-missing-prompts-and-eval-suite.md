# Missing Versioned Prompts and Evaluation Suite

**Status:** Closed. The one prompt in use, the letter, is in `prompts/jooya/letter` with its test cases.

**Severity:** High
**Area:** AI
**SAI reference:** SAI-05

**Evidence:**
- Repository root (absence of `prompts/` directory)
- [.github/workflows/ci.yml](../.github/workflows/ci.yml#L16-L85)

**Description:**
**SAI-05 (see shared-ai-architecture.md §8):** The repository completely lacks a `prompts/` directory. Each Resana service is required to independently own its prompt templates, golden evaluation datasets (`golden.jsonl`), and automated evaluation runner (`eval.py`) for regression testing in CI.

**Impact:**
Without versioned prompts and CI evaluations, prompt regressions cannot be detected before deployment, and prompt behavior cannot be audited or improved systematically.

**Remediation:**
Create a `prompts/` directory at the repository root containing versioned prompt templates for opportunity matching, fact-locked cover letter generation, and conversational intake. Provide `golden.jsonl` with annotated Persian and English test cases and an `eval.py` script. To evaluate prompts, instantiate an OpenAI-compatible client with `LITELLM_BASE_URL` / `LITELLM_API_KEY` and call `chat-default`, and wire the evaluation step into `.github/workflows/ci.yml`.

**Related:**
- [docs/rules/shared-ai-architecture.md §3, §8](../docs/rules/shared-ai-architecture.md#3-what-is-shared-vs-per-service)
- [docs/rules/engineering-handbook.md §9.8](../docs/rules/engineering-handbook.md#98-ai-eval)
- [AI-001](../issues/AI-001-missing-litellm-client.md)
