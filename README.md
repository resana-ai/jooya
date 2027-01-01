<p align="center"><img src="apps/web/public/reference/mark.svg" alt="Jooya" width="64" height="64"></p>

<h1 align="center">Jooya</h1>

<p align="center"><strong>Write an application that sounds like you</strong></p>

Jooya helps you judge whether an opening fits and draft a letter from your experience. Check each claim against the facts, edit the wording and decide whether to approve the draft or send it back for another pass.

<p align="center">
<a href="docs/guide/en/features.md"><img src="docs/guide/badges/features.svg" alt="12 Guides" height="28"></a>
<a href="docs/guide/en/interfaces.md#http-operations"><img src="docs/guide/badges/interfaces.svg" alt="81 API" height="28"></a>
<a href="docs/guide/en/agents.md#registered-workflows"><img src="docs/guide/badges/agents.svg" alt="2 Workflows" height="28"></a>
<a href="docs/guide/en/interfaces.md#mcp-tools"><img src="docs/guide/badges/tools.svg" alt="60 MCP tools" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/kubernetes.svg" alt="8 Workloads" height="28"></a>
</p>

<p align="center">
<a href="DEVELOPMENT.md"><img src="docs/guide/badges/python.svg" alt="Python" height="28"></a>
<a href="docs/guide/en/interfaces.md"><img src="docs/guide/badges/fastapi.svg" alt="FastAPI" height="28"></a>
<a href="docs/architecture/system.json"><img src="docs/guide/badges/postgres.svg" alt="PostgreSQL" height="28"></a>
<a href="docs/guide/en/index.md"><img src="docs/guide/badges/web.svg" alt="Next.js" height="28"></a>
</p>

<p align="center">
<a href="docs/guide/en/index.md">Start here</a> · <a href="docs/guide/en/features.md">Features</a> · <a href="docs/guide/en/agents.md">AI agents</a> · <a href="docs/guide/en/deployment.md#deploy-kubernetes">Kubernetes</a> · <a href="docs/guide/en/deployment.md#deploy-infrastructure">OpenTofu &amp; Terraform</a> · <a href="docs/guide/en/interfaces.md">API and MCP</a> · <a href="docs/explore.html">Interactive manual (open from checkout)</a>
</p>

<p align="center">
<a href="docs/guide/en/features.md">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/journey.png">
  <img src="docs/images/journey.gif" alt="Jooya workflow. Search for openings → Prepare and change a letter → Approve or reject" width="100%">
</picture>
</a>
</p>

**1** [Search for openings](docs/guide/en/features.md#topic-hunt) · **2** [Prepare and change a letter](docs/guide/en/features.md#topic-letter) · **3** [Approve or reject](docs/guide/en/features.md#topic-approve)

### Inside Jooya

Prepare a personal application and decide exactly when it leaves. A personal job agent that finds openings, prepares each application and waits for your approval before sending.

[![Jooya home in dark mode](docs/images/resana-dark.png)](docs/guide/en/index.md)

## Start with a real task

### Write a letter for one specific opening

Review a saved opening, compare the job description with a selected résumé and prepare a short application. Check the employer, recipient, document version and letter before making the final decision.

**[Open Today to see the two application letters waiting for review.](docs/guide/en/features.md#topic-letter)**

![Open Today to see the two application letters waiting for review.](docs/images/workspace.png)

### Follow the workflow

<p align="center"><img src="docs/guide/figures/guide-hunt.svg" alt="Search for openings" width="624"></p>

| Step | Guide | How to check your work |
| --- | --- | --- |
| 1 | [Search for openings](docs/guide/en/features.md#topic-hunt) | Check the city, pay and match criteria on one result before drafting a letter. |
| 2 | [Prepare and change a letter](docs/guide/en/features.md#topic-letter) | Read the rewrite against your original. Restore the previous text if it adds a claim. |
| 3 | [Approve or reject](docs/guide/en/features.md#topic-approve) | Check the application receipt after a lost response before trying to submit again. |

**[Check the Platform Engineer fit score and see which skills match.](docs/guide/en/features.md#topic-hunt)**

![Check the Platform Engineer fit score and see which skills match.](docs/images/workflow.png)

> [!TIP]
> **An application has a separate delivery status.** Review the address, attached résumé and letter together. When you decline a proposal, return to the application history. Only a separate delivery receipt establishes that an approved application reached the next step.

The first-party assistant can read and update settings and prepare application changes within its granted rights. Inspect the employer, chosen résumé, letter and destination before a send. Check delivery independently.

**[Review a letter and its supporting facts before sending it yourself.](docs/guide/en/features.md#topic-send-yourself)**

![Review a letter and its supporting facts before sending it yourself.](docs/images/detail.png)

### Decide where the assistant should look

Set separate schedules and daily limits for different kinds of work. Block employers you want to leave out of the search. Before approving a letter, open the posting and check how the draft describes your experience.

**[Compare schedules and daily limits across saved searches.](docs/guide/en/features.md#topic-hunt)**

![Compare schedules and daily limits across saved searches.](docs/images/page.png)

## AI agents and human review

<p>
<a href="docs/guide/en/agents.md"><img src="docs/guide/badges/copilot.svg" alt="AI assistant" height="28"></a>
<a href="docs/guide/en/agents.md#access-and-effects"><img src="docs/guide/badges/permissions.svg" alt="Permissions" height="28"></a>
</p>

Open Copilot in the relevant account. Try this request against a record you can inspect.

<p align="center"><img src="docs/guide/figures/ai.svg" alt="Request, assistant and review in Jooya" width="624"></p>

> [!NOTE]
> List my applications in Jooya and identify which ones are waiting for me. Show the next manual step for each. Do not submit any application.

Choose **Check applications waiting for me** in the workflow guide. The registered agent is `resana.talent_copilot`. This sequence uses registered tools. A draft can be ready while submission is still pending. Look for the recorded outcome before retrying a delayed job. If a source opens an external form, finish that step on the named site.

<details>
<summary>Trace the agent’s tool calls</summary>

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Jooya
    Person->>Run: jooya_applications
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_jooya_applications
    P0-->>Run: Result or request for review
    Run->>P0: list_jooya_opportunities
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

</details>

> [!IMPORTANT]
> Check the active account and workspace before confirming a proposal. If a tool stops at a permission or approval step, inspect the saved record before retrying.

[![The Jooya AI guide and example request](docs/images/assistant-guide.png)](docs/guide/en/agents.md)

> [!CAUTION]
> Delivery can succeed while the page is still waiting for a response. Review the last attempt and its recipient before retrying a send.

**[In a separate example account, check which employers Jooya will skip.](docs/guide/en/features.md#topic-start)**

![In a separate example account, check which employers Jooya will skip.](docs/images/context.png)

## System design

Jooya records drafts, approvals and the delivery state separately. Review the company, résumé and message before approval. An approved draft can still be waiting to send. Choose a Jaryan opening and a Vitrin résumé. Jooya keeps the application history. The signed-in person checks the final version and any destination-specific instructions.

[![Jooya system architecture, components and data flow](docs/images/system-design.png)](docs/images/system-design.svg)

Open the [architecture explorer](docs/architecture/explore.html) in your checkout. Select a service to follow the request, trace a Copilot review or change replica counts to see how Kubernetes resource requests change.

[Open the vector diagram](docs/images/system-design.svg) · [Diagram source](docs/architecture/system.py) · [Components and data paths](docs/architecture/system.json) · [Rendering instructions](docs/architecture/render.md)

<details>
<summary>Trace an individual request</summary>

```mermaid
flowchart LR
  U["Applicant"] --> W["Selected job and résumé"]
  W --> P["Jooya API"]
  P --> C["Application preview"]
  C --> S[("A draft awaiting a decision")]
  U -. "Connected workflow" .-> A["Resana Copilot"]
  A --> G["Core identity and tool policy"]
  G --> P
  A -. "Optional inference" .-> M["Model router"]
  S --> V["Applications"]
```

</details>

**81 documented HTTP operations** · **60 MCP tools** · **2 guided workflows** · **12 feature guides**

Use the [interface inventory](docs/guide/en/interfaces.md) to identify the operation and its product. The [interactive reference](apps/web/public/reference/index.html) includes the exported request and response definitions. A registered tool still needs the relevant user's access and an enabled product.

## Install with Docker

<p>
<a href="docs/guide/en/deployment.md#deploy-docker"><img src="docs/guide/badges/docker.svg" alt="Docker Compose" height="28"></a>
</p>

Run these commands in a checkout of this repository with Docker, Compose v2 and Make available. Start Core and register the web callback and service credential. Set a fresh session secret. Reserve separate PostgreSQL and Valkey ports for this stack. Use a private draft and keep sending disabled while checking the approval screen.

```bash
set -eu
test -f .env || cp .env.example .env
export JOOYA_POSTGRES_PORT=5434 JOOYA_VALKEY_PORT=6381
docker compose up --build
```

Open [the development site](http://localhost:3340). Reserve the published host ports `3340`, `5434`, `6381`, `9340`, `9341` when running the complete development stack. Use the same Compose project when reading the logs.

```bash
docker compose ps
docker compose logs --tail=60 web api chat agent apply
```

[Deployment guide](docs/guide/en/deployment.md) · [First workflow](docs/guide/en/features.md) · [Developer setup](DEVELOPMENT.md)

## Kubernetes and Helm

<p>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/helm.svg" alt="Helm" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/kubernetes.svg" alt="Jooya Helm chart and 8 workloads" width="624"></p>

The [jooya chart](deploy/helm/jooya/Chart.yaml) describes 8 application components. Inspect its [values](deploy/helm/jooya/values.yaml) and render a preview before selecting an environment.

```bash
set -eu
umask 077
chart=deploy/helm/jooya
helm lint "$chart"
preview=$(mktemp)
helm template jooya "$chart" --namespace resana > "$preview"
grep '^kind:' "$preview" | sort | uniq -c
printf 'Review %s locally\n' "$preview"
```

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.api` | Yes | 2 | 250m | 512Mi | HPA 2–10 |
| `components.web` | Yes | 2 | 200m | 256Mi | HPA 2–8 |
| `components.chat` | Yes | 2 | 200m | 256Mi | Off |
| `components.agent` | No | 1 | 200m | 512Mi | Off |
| `components.apply` | Yes | 1 | 200m | 512Mi | Off |
| `components.relay` | Yes | 1 | 50m | 256Mi | Off |
| `components.consumer` | Yes | 1 | 50m | 256Mi | Off |
| `components.browser` | No | 1 | 500m | 1Gi | Off |

At the chart minimum, 9 application pods request 1.6 CPU cores and 3,072 MiB of RAM. [Compare replica counts](docs/explore.html?lang=en#kubernetes) in the downloaded guide and export the estimate as JSON.

The table shows requests per replica and the chart’s autoscaling range. A dash means the value is unspecified. KEDA workloads require its operator and event sources.

> [!WARNING]
> Allow capacity for data services, system pods and overlapping replicas during a rollout. Keep cluster credentials and production values out of the checkout.

Track chat, drafting and application delivery separately. On interruption, compare the approval with the original draft and delivery receipt. Resume only the step still waiting. Keep browser tasks isolated from the public web tier.

## Ansible release checks

<p>
<a href="docs/guide/en/deployment.md#deploy-ansible"><img src="docs/guide/badges/ansible.svg" alt="Ansible" height="28"></a>
</p>

Use [the release playbook](deploy/ansible/release.yml) from the product checkout. The initial check leaves the cluster unchanged. Prepare an absolute, private values file for your target environment.

```bash
python3.13 -m venv .release-venv
. .release-venv/bin/activate
python -m pip install ansible==13.8.0
ansible-galaxy collection list kubernetes.core
helm version --short
ansible-playbook -i localhost, deploy/ansible/release.yml --check
```

[Review values, rollout and recovery](docs/guide/en/deployment.md) before enabling an install. Choose a single owner for a release. Check the existing state before switching tools.

## OpenTofu, Terraform and GitOps

<p>
<a href="docs/guide/en/deployment.md#deploy-infrastructure"><img src="docs/guide/badges/tofu.svg" alt="OpenTofu" height="28"></a>
<a href="deploy/cloud/preview/main.tf"><img src="docs/guide/badges/terraform.svg" alt="Terraform" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-vagrant"><img src="docs/guide/badges/vagrant.svg" alt="Vagrant" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-flux"><img src="docs/guide/badges/flux.svg" alt="Flux GitOps" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/infrastructure.svg" alt="OpenTofu, Helm and Terraform" width="624"></p>

Compare a local render of the jooya chart with the Helm provider. Install Python 3.10+, Helm 3 and one of the two supported engines. Pick one command and set the preview Kubernetes version to match your target.

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

The sample chart renders **30 Kubernetes objects** without test hooks. Open the [OpenTofu guide](docs/explore.html?lang=en&engine=tofu#infrastructure) or [Terraform guide](docs/explore.html?lang=en&engine=terraform#infrastructure) in the checkout to compare the JSON counts, then review the plan with the release owner.

| Path | What it does |
| --- | --- |
| [OpenTofu and Terraform](deploy/cloud/preview/main.tf) | Compare resources by kind with a provider plan. The preview has no writable release. |
| [Remote state](deploy/cloud/release/main.tf) | Prepare a separate stage, review the Kubernetes namespace and lock state before applying a plan. |
| [Vagrant lab](deploy/cloud/Vagrantfile) | Package the chart at HEAD. Compare both engines in an isolated Ubuntu or Debian guest. |
| [Flux GitOps](deploy/cloud/run.py) | Generate a suspended HelmRelease for a reviewed Git source and a namespace-scoped values Secret. |

### Verify a release from GitHub and GHCR

<p>
<a href="docs/releases.md"><img src="docs/guide/badges/ghcr.svg" alt="GHCR" height="28"></a>
<a href=".github/workflows/release.yml"><img src="docs/guide/badges/signatures.svg" alt="Signatures" height="28"></a>
</p>

[Download the release package](https://github.com/resana-ai/jooya/releases) · [Browse GitHub Packages](https://github.com/orgs/resana-ai/packages)

Before rolling out Jooya, match the signed container images to the Helm chart and Git commit. The [release guide](docs/releases.md) lists the image paths, checksums and verification commands.

[Follow the release, VM and GitOps instructions](docs/guide/en/deployment.md) · [Explore the interactive guide](docs/explore.html#infrastructure)

## Explore the guides

[![Jooya interactive manual in dark mode](docs/images/manual-dark.png)](docs/explore.html)

Open `docs/explore.html` from the checkout in your browser. Select a numbered part of the illustration, search for a feature with **Ctrl+K** and follow its links to the relevant API and agent tools. The Markdown editions work directly in the repository.

[English guides](docs/guide/en/index.md) · [Workflow steps](docs/guide/en/agents.md) · [API inventory](docs/guide/en/interfaces.md)

[Docker Compose](docs/guide/en/deployment.md#deploy-docker) · [Helm](docs/guide/en/deployment.md#deploy-kubernetes) · [Ansible](docs/guide/en/deployment.md#deploy-ansible) · [OpenTofu and Terraform](docs/guide/en/deployment.md#deploy-infrastructure) · [Vagrant](docs/guide/en/deployment.md#deploy-vagrant) · [Flux](docs/guide/en/deployment.md#deploy-flux)
