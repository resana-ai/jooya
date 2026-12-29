# Kubernetes CronJobs Reference Nonexistent Python Modules

**Status:** Closed. The CronJobs start modules that exist, and `tests/integration/test_processes.py` checks them.

**Severity:** Critical
**Area:** K8s

**Evidence:**
- [deploy/helm/jooya/values.yaml](../deploy/helm/jooya/values.yaml#L95-L119)
- [apps/agent/src/jooya_agent/hunt/](../apps/agent/src/jooya_agent/hunt)
- [apps/apply/src/jooya_apply/queue/](../apps/apply/src/jooya_apply/queue)

**Description:**
The Helm chart `values.yaml` configures three scheduled CronJobs:
1. `daily-hunt`: executes `["python", "-m", "jooya_agent.hunt.daily_hunt"]`
2. `veto-release`: executes `["python", "-m", "jooya_apply.queue.veto_release_job"]`
3. `weekly-digest`: executes `["python", "-m", "jooya_agent.reporting.weekly_digest"]`

However, neither `daily_hunt.py` nor `veto_release_job.py` exists on disk:
- `apps/agent/src/jooya_agent/hunt/` contains `retrieval.py`, `filters.py`, `dedup.py`, `url_parser.py`.
- `apps/apply/src/jooya_apply/queue/` contains `veto_queue.py`, `veto_worker.py`, `purge.py`.

**Impact:**
When deployed to Kubernetes, the `daily-hunt` and `veto-release` CronJobs fail immediately upon pod startup with `ModuleNotFoundError: No module named 'jooya_agent.hunt.daily_hunt'` and `ModuleNotFoundError: No module named 'jooya_apply.queue.veto_release_job'`. No job hunts or veto queue releases occur in production.

**Remediation:**
Either:
1. Create wrapper entrypoint scripts `apps/agent/src/jooya_agent/hunt/daily_hunt.py` and `apps/apply/src/jooya_apply/queue/veto_release_job.py` with executable `if __name__ == "__main__":` blocks.
2. Or update `values.yaml` to execute the existing worker modules (e.g., `["python", "-m", "jooya_apply.queue.veto_worker"]`).

**Related:**
- [docs/rules/engineering-handbook.md §11.5](../docs/rules/engineering-handbook.md#115-other-components)
- [INFRA-002](../issues/INFRA-002-missing-worker-entrypoints-in-dockerfiles.md)
