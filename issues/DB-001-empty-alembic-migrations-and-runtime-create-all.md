# Empty Alembic Migrations Directory and Runtime Schema Creation

**Status:** Closed. The schema is made by Alembic migrations only.

**Severity:** High
**Area:** DB

**Evidence:**
- [packages/py-common/src/py_common/db/migrations/versions/](../packages/py-common/src/py_common/db/migrations/versions) (empty directory)
- [apps/api/src/jooya_api/main.py](../apps/api/src/jooya_api/main.py#L25-L26)
- [deploy/helm/jooya/templates/migrate-job.yaml](../deploy/helm/jooya/templates/migrate-job.yaml#L31)

**Description:**
The Alembic migrations folder `packages/py-common/src/py_common/db/migrations/versions/` contains no revision scripts. Instead, `apps/api/src/jooya_api/main.py` executes `Base.metadata.create_all` during FastAPI application startup.

**Impact:**
1. The pre-sync Helm Job `jooya-migrate` (`alembic upgrade head`) executes without applying any schema changes.
2. In production environments where multiple API replicas start concurrently, executing `create_all` at runtime causes race conditions, lock contention, and schema inconsistencies.
3. Database schema migrations cannot be versioned, rolled back, or audited cleanly.

**Remediation:**
1. Generate the initial schema migration script using `uv run alembic revision --autogenerate -m "initial_schema"`.
2. Remove `await conn.run_sync(Base.metadata.create_all)` from `jooya_api/main.py` lifespan.
3. Ensure the pre-sync migrate Job in Helm exclusively manages database schema creation and upgrades.

**Related:**
- [docs/rules/engineering-handbook.md §6.6](../docs/rules/engineering-handbook.md#66-data-and-migration)
- [docs/rules/engineering-handbook.md §11.5](../docs/rules/engineering-handbook.md#115-other-components)
