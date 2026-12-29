# HTTPRoute Lacks Routing for Jooya-Chat Webhook Gateway

**Status:** Closed. `httproute.yaml` sends the chat paths to jooya-chat. `/api` belongs to the web app.

**Severity:** High
**Area:** K8s

**Evidence:**
- [deploy/helm/jooya/templates/httproute.yaml](../deploy/helm/jooya/templates/httproute.yaml#L14-L43)
- [deploy/helm/jooya/values.yaml](../deploy/helm/jooya/values.yaml#L52-L65)
- [apps/chat/src/jooya_chat/routes/chat.py](../apps/chat/src/jooya_chat/routes/chat.py#L21)

**Description:**
The Envoy Gateway `HTTPRoute` template only defines rules for `/api` (rewritten to `/` for `jooya-api`), `/mcp` (for `jooya-api`), and `/` (for `jooya-web`). The `jooya-chat` deployment (port 8001), which serves webhook traffic from Telegram, Bale, and chat turns, has no routing rule configured in `httproute.yaml`.

**Impact:**
External webhook traffic from Telegram and Bale bots cannot reach the `jooya-chat` service in production Kubernetes, rendering the conversational bots non-functional.

**Remediation:**
Add a routing rule to `httproute.yaml` matching prefix `/chat` or `/v1/chat` and routing to backend service `{{ include "jooya.fullname" . }}-chat` on port `{{ .Values.components.chat.port }}`.

**Related:**
- [docs/rules/engineering-handbook.md §11.5](../docs/rules/engineering-handbook.md#115-other-components)
