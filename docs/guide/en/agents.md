# Jooya · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

Review a saved opening, compare the job description with a selected résumé and prepare a short application. Check the employer, recipient, document version and letter before making the final decision.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> List my applications in Jooya and identify which ones are waiting for me. Show the next manual step for each. Do not submit any application.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Jooya](../../images/assistant-guide.png)

## Check applications waiting for me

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

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

A draft can be ready while submission is still pending. Look for the recorded outcome before retrying a delayed job. If a source opens an external form, finish that step on the named site.

Review the address, attached résumé and letter together. When you decline a proposal, return to the application history. Only a separate delivery receipt establishes that an approved application reached the next step.

## Registered workflows

### Find openings and check my résumés

`job_search` · `resana.talent_copilot` · Tool sequence

**Inputs** `job`

1. `jaryan.search_jobs`
2. `vitrin.list_resumes`
3. `jooya.list_jooya_applications`

### Check applications waiting for me

`jooya_applications` · `resana.talent_copilot` · Tool sequence

**Inputs** —

1. `jooya.list_jooya_applications`
2. `jooya.list_jooya_opportunities`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`read` × 35 · `write` × 25

For a proposed change, compare the destination, contents, subject and effect with the source. Decline a stale proposal. After approval, open the resulting record in the product. For external actions, check the separate delivery or acceptance receipt.

[Interface and permission inventory](interfaces.md)

## Connect a model in Core

Configure inference on the Core service. Supply the credential through the server's secret manager. Keep it out of the browser, repository, image and logs. Free routes depend on provider capacity and the models currently in its catalogue.

```dotenv
CORE_AI_FREE_MODELS_ONLY=true
CORE_AI_OPENROUTER_DATA_COLLECTION=deny
CORE_AI_TRACE_CONTENT=false
```

For OpenRouter, provide `CORE_AI_OPENROUTER_API_KEY` on the server. Use a synthetic record and inspect the selected route, usage, cost, result and run identifier. A guided workflow may complete entirely through tools. Look for the actual inference receipt to confirm a model call.

## When a run stops

| Symptom | Next check |
| --- | --- |
| Tool unavailable | Check installation, account, scope and consent in that order. |
| Waiting for a decision | Inspect the revision, the eligible reviewer and required votes. |
| Incomplete model response | Keep the original draft. Inspect the finish reason and route capacity. |
| Unknown outcome after retry | Read the run history and target record before submitting another change. |

Track chat, drafting and application delivery separately. On interruption, compare the approval with the original draft and delivery receipt. Resume only the step still waiting. Keep browser tasks isolated from the public web tier.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
