# Missing Worker Entrypoint Modules for Container Images

**Status:** Closed. Every Python app has a `__main__` module.

**Severity:** High
**Area:** Infra

**Evidence:**
- [docker-bake.hcl](../docker-bake.hcl#L24-L46)
- [deploy/docker/python.Dockerfile](../deploy/docker/python.Dockerfile#L43-L48)
- [apps/agent/src/jooya_agent/](../apps/agent/src/jooya_agent)
- [apps/apply/src/jooya_apply/](../apps/apply/src/jooya_apply)
- [apps/browser/src/jooya_browser/](../apps/browser/src/jooya_browser)

**Description:**
`docker-bake.hcl` defines build targets for `agent`, `apply`, and `browser` using `python.Dockerfile`. The Dockerfile sets `ENTRYPOINT ["python", "-m"]` with default `CMD ["jooya_api"]`. However, neither `__main__.py` nor `main.py` exists in `apps/agent/src/jooya_agent`, `apps/apply/src/jooya_apply`, or `apps/browser/src/jooya_browser`.

**Impact:**
Any container built and started for `agent`, `apply`, or `browser` fails immediately with `No module named ...` or executes the wrong module (`jooya_api`).

**Remediation:**
Create proper `main.py` and `__main__.py` entrypoint scripts in each worker package, and configure each Bake target or Kubernetes deployment to pass the appropriate module command (e.g., `["python", "-m", "jooya_agent.main"]`).

**Related:**
- [docs/rules/engineering-handbook.md §6.4, §10.1, §10.4](../docs/rules/engineering-handbook.md#101-python-service-dockerfile-api-and-workers)
- [INFRA-001](../issues/INFRA-001-compose-missing-worker-services.md)
