# Broken Vitest Symlinks in Frontend Node Modules

**Status:** Closed. The web app was rebuilt and `pnpm test` runs its tests.

**Severity:** Medium
**Area:** Frontend

**Evidence:**
- [apps/web/package.json](../apps/web/package.json#L10) (`"test": "vitest run"`)
- Local execution output: `Cannot find module '.../apps/web/node_modules/vitest/vitest.mjs'`

**Description:**
Executing frontend tests via `pnpm test` or `npm test` fails because `apps/web/node_modules/vitest/vitest.mjs` is missing or contains broken workspace symlinks.

**Impact:**
Frontend developers cannot run local unit tests with `vitest` without first troubleshooting and reinstalling node modules.

**Remediation:**
Clean existing node modules and re-run workspace installation:
```bash
rm -rf node_modules apps/web/node_modules
pnpm install
```

**Related:**
- [docs/rules/engineering-handbook.md §7, §9.5](../docs/rules/engineering-handbook.md#95-unit---frontend)
- [ENV-001](../issues/ENV-001-missing-env-dev-and-pnpm-version-mismatch.md)
