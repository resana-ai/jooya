# Helm Chart Missing ServiceMonitor and Explicit LiteLLM Network Egress

**Status:** Closed. `servicemonitor.yaml` exists. The LiteLLM rule is not needed because AI goes through Core.

**Severity:** Medium
**Area:** K8s

**Evidence:**
- [deploy/helm/jooya/templates/](../deploy/helm/jooya/templates) (absence of `servicemonitor.yaml`)
- [deploy/helm/jooya/templates/networkpolicy.yaml](../deploy/helm/jooya/templates/networkpolicy.yaml#L48-L116)

**Description:**
Per Engineering Handbook §11.5, every production service chart must include a `ServiceMonitor` resource for Prometheus scraping. In addition, `networkpolicy.yaml` defines a strict default-deny with whitelisted egress to DNS, PostgreSQL, Kafka, Valkey, and Core, but lacks an explicit egress rule for the shared LiteLLM gateway service.

**Impact:**
Prometheus does not discover and scrape metric endpoints for jooya components. If the shared LiteLLM gateway is deployed on an internal Kubernetes service address outside the allowed namespaces/ports, all AI egress traffic will be dropped by NetworkPolicy.

**Remediation:**
1. Add `servicemonitor.yaml` to `deploy/helm/jooya/templates/` targeting component service endpoints (`/metrics`).
2. Add an egress rule in `networkpolicy.yaml` allowing TCP traffic to the LiteLLM gateway namespace and service port.

**Related:**
- [docs/rules/engineering-handbook.md §11.5](../docs/rules/engineering-handbook.md#115-other-components)
- [docs/rules/shared-ai-architecture.md §2, §5](../docs/rules/shared-ai-architecture.md#2-request-path)
- [AI-001](../issues/AI-001-missing-litellm-client.md)
