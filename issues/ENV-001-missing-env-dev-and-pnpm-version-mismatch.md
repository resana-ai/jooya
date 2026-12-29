# Missing Environment Template and Toolchain Version Mismatches

**Status:** Closed. `.env.example` and `.env.dev` list the variables that are read, and `package.json` pins pnpm.

**Severity:** Medium
**Area:** Env

**Evidence:**
- Repository root (absence of `.env`, `.env.dev`, `.env.example`)
- [package.json](../package.json#L5) (`pnpm@9.15.4`)
- [pyproject.toml](../pyproject.toml#L6) (`requires-python = ">=3.12"`)
- [.github/workflows/ci.yml](../.github/workflows/ci.yml#L27,L41) (Python 3.12, Node 22)

**Description:**
The repository lacks `.env.example` or `.env.dev` templates documenting required environment variables for local development and container operation. Furthermore, the repository specifies `pnpm@9.15.4` and Python `>=3.12` / Node 22, diverging from Engineering Handbook §3 specifications which mandate Python 3.14, Node 24, and pnpm 12.

**Impact:**
New developers cannot easily bootstrap local environments without reverse-engineering required variables from source code. Toolchain discrepancies between CI, Docker, and developer environments risk version drift and unexpected runtime behavior.

**Remediation:**
1. Commit `.env.example` and `.env.dev` containing all database, cache, and LiteLLM configuration keys.
2. Update `package.json` packageManager to `pnpm@12.x`.
3. Update `pyproject.toml` to `requires-python = ">=3.14"` and update CI workflow to install Python 3.14 and Node 24.

**Related:**
- [docs/rules/engineering-handbook.md §3](../docs/rules/engineering-handbook.md#3-stack-and-versions)
