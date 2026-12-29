# Developing Jooya

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## From a search to a receipt

```mermaid
sequenceDiagram
    actor Owner as Applicant
    participant Web as Jooya web
    participant API as Jooya API
    participant Core as Resana Core
    Owner->>Web: Choose an opening and review a draft
    Web->>API: Read the applicant's pending card
    Web->>Core: Check the current application résumé
    Core-->>Web: File version, no file, or unavailable
    alt Applicant rejects
        Owner->>Web: Reject
        Web->>API: Close the card and save the opening
    else Applicant approves reviewed package
        Owner->>Web: Confirm exact wording, recipient and delay
        Web->>API: Record consent
        opt Cancellation period is open
            Owner->>Web: Take it back before the deadline
            Web->>API: Cancel the submission
        end
        opt Eligible direct submission after checks
            API->>Core: Submit with pinned résumé and idempotency key
            Core-->>API: Application and consent receipt
            API-->>Web: Show status for this applicant
        end
    end
```

<details open>
<summary><strong>Start a search without applying</strong></summary>

1. Sign in and finish your [profile](http://localhost:3340/en/start).
2. Create a [search](http://localhost:3340/en/settings/searches) for a role, city, remote preference and schedule. Use a sentence or fill in the fields yourself.
3. Review [exclusion rules](http://localhost:3340/en/settings/rules). Try a rule against last week's openings before accepting it.
4. Choose an opportunity and compare the suggestions with the posting. Preparing or editing a draft does not submit it.

</details>

<details>
<summary><strong>Restore openings after a bulk change</strong></summary>

Select openings on the [current page](http://localhost:3340/en/opportunities), choose an action and press **Go**. The result shows how many openings changed and how many were skipped. Use **Undo** immediately or **Undo for unchanged openings** while the selection appears in recent activity on [Today](http://localhost:3340/en/today).

For seven days, the signed-in applicant can restore the original status and dismissal reason of each unchanged opening. A later decision, including another decision that returned the opening to the same list, takes precedence. Undo leaves accepted rules, letters and applications alone.

The API returns an `undo_id` for a successful user selection. Send only that ID in the path of `POST /v1/opportunities/several/{receipt_id}/undo`. This action is unavailable to agents. The activity feed omits the private history of reasons.

</details>

<details>
<summary><strong>Draft a letter from selected facts, even without AI</strong></summary>

1. Open an application awaiting review on [Today](http://localhost:3340/en/today). If the package includes facts about you, select the letter language and choose **Write from my facts**.
2. Check only the statements you want to include. Use **Mention this role** to add a visible job title and employer. You can also write a personal introduction in up to 280 characters and edit the greeting and sign-off.
3. Review the complete preview. Composing locally works even after an AI draft failed to finish. If your workspace offers AI corrections, requesting one for your introduction sends just that line and your editing instructions. Check the suggested changes before using them.
4. Choose **Use this draft** to put the full text in the editor, or cancel to leave the current letter in place. You can still undo or edit. For a new AI draft, use the separate rewrite action. Check every claim and screening answer before deciding whether to approve.

If the job details, résumé or supporting facts have changed since you opened the review, keep a copy of your edits before loading the latest version. Check the new information before using an earlier answer. Neither previewing a letter nor moving it into the editor sends an application.

For screening questions, add one question per line. **Answer myself** adds blank entries without looking up previous answers or using AI. **Suggest answers** is a separate choice. You can request a suggestion later for one unanswered question. Only checked answers go into the review.

The manual choice uses `POST /v1/approvals/{card_id}/questions`. Update the API before the web app. An older API will reject this route, and the web app will keep the questions in the text box. It never retries manual entry through the model endpoint.

</details>

<details>
<summary><strong>Decide whether a particular employer should receive a draft</strong></summary>

Use [Today](http://localhost:3340/en/today) or the assistant’s link to open the exact approval card. The API resolves `GET /v1/approvals/pending?card_id=…` for the signed-in applicant, even when the card is on a later page. Verify the employer, résumé state, letter, answers and cancellation period before confirming. A changed résumé requires a new review.

If you pause Jooya while another tab is open, a stale approval cannot send the draft. Resuming keeps cancelled applications closed. After a network interruption, choose **Check application status** before deciding whether to retry.

</details>

## What it does

- **Search on your schedule.** Set different hours for each search, run it immediately, or paste a posting from another site. Check supported matches against quotations from the original posting.
- **Understand a search.** Inspect the criteria, which rules removed an opening and what remained. Stop a running search or undo a finished one. Try a rule against last week's postings without saving anything.
- **Control exclusions.** Repeated dismissals can generate suggestions. Review a rule before enabling it, then edit, disable or remove it at any time.
- **Choose a next step.** The dashboard suggests up to four actions from your own records using deterministic rules.
- **Draft from known facts.** Ask AI for a letter or help with employer questions. Jooya checks measurable claims against your saved facts. Read every proposal before use, especially statements that require judgment.
- **Approve the exact version.** Check the recipient and the full application. A change invalidates the review. You can reserve up to a day to cancel.
- **Track delivery.** Jooya can send directly to participating employers on Resana. For other channels, send the application yourself and record its status. If the employer is silent you can review a follow-up draft.
- **Pause at any time.** Use the pause button to stop the agent. Only you can resume.
- **Manage your account.** Chat in Persian or English, review the weekly report and request an export or deletion of your data.

The following integrations depend on each product's registration and availability in Core.

| Product | What happens |
|---|---|
| Core | the employer's answer (`core.application.status_changed`) shows on the application and in the weekly report |
| Jaryan | an opening from the person's alert (`jaryan.alert.matched`) is weighed under the same rules |
| Shafaf | the employer's rating and the usual pay, with a link to the source |
| Sohbat | a link to practise the interview |
| Vitrin | a résumé sent by Core hand-off is shown at `/import/{id}` and kept after the person confirms |

`vitrin.resume.exported` and `core.approval.decided` are received without changing an application. The first names no person, and Jooya asks for approval on its own pages.

Agents reach the same rules through the MCP tools at `/mcp/`, listed in [docs/agent-actions.md](docs/agent-actions.md) and declared with their classes in `deploy/resana/product.yaml`. None of them can approve or send.

## Recovering a direct application

For direct applications, Jooya Web needs `core.me:read` and `core.apply:write`. It reads
`GET /platform/v1/me/application-resume` with the candidate's access token. Include both scopes in
any `OIDC_SCOPES` override and sign in again after upgrading. The approval shows the main résumé
saved in Core, its save time, the employer, the exact letter, selected answers and contact consent.
The person can open their Core résumé and reload to review a new version. A failed lookup blocks
approval. A confirmed absence lets the person apply without attaching a résumé.

Approval pins `expected_resume_id`, including null when the candidate reviewed a submission
without a file. The web flow calls `POST /platform/v1/me/applications` as the candidate. Only the
publisher receives the application grant. A hiring company using Kadr can receive an application
without installing Jooya. Any required screening questions must be answered on the source page.

If delivery is interrupted, reopen the same application and choose the retry action. The action
calls `POST /v1/submissions/{submission_id}/retry`. Jooya checks the account, opening, limits,
original approval and file version before resending with the same Core idempotency key. Workers
cannot replay a candidate's token. If the résumé changes, review a fresh package. Legacy or chat
decisions without a reviewed version cannot attach an existing file. Upgrade Core, the Jooya API,
the event consumer and the application worker together. Complete the access review for the new
client scope before enabling this flow in production.

After a lost response, use **Check application status** or reopen the approval URL.
The read-only approval summary identifies the existing submission only for an approved card.
The application page shows the Core receipt and what to do next. A receipt confirms storage in
Core. An employer's response appears separately.

Follow **Manage applications in Resana** from the receipt to withdraw an eligible application.
Jooya handles the Core withdrawal event and grant revocation independently. Revocation closes
sharing. Withdrawal ends the application. Both stop follow-ups and clear obsolete next steps
while preserving the original receipt. Repeated or delayed employer events cannot reopen either.

## Reviewing older applications and deadlines

Selecting a role from Applications keeps the search text, status and page on the detail URL.
Use the Applications breadcrumb to return to that row, even after refreshing the detail page.

Today counts pending approvals and open actions across the full queue. The five application
links show the soonest cancellation deadlines first. The API uses `GET /v1/submissions?group=yours`
for that order and returns the total in `X-Total-Count`. Once the deadline passes, the application
is listed separately under **Past the cancellation deadline** until delivery settles.
`GET /v1/submissions?status=elapsed` finds those applications. This filter uses the deadline
and the stored `veto_window` status. Only an actual submission receives a delivery receipt.

## What it cannot do yet

- Apply to an employer who is not on Resana, or send from the person's own mailbox.
- Tell Telegram or Bale about a match. Jooya publishes `jooya.match.found`. Core has to know the event and send the message. Approval stays on Jooya's own page.
- Link a Telegram or Bale account. The mini app sign-in answers `account-link-required`.
- Show a browser preview of an outside form (`preview_unavailable`).

## How it fits together

| Path | What |
|---|---|
| `apps/api` | FastAPI, the MCP server, the event relay and consumer |
| `apps/chat` | chat turns, forwarded postings, voice |
| `apps/agent` | the daily search, matching, the weekly report |
| `apps/apply` | the letter, the time to call back, sending |
| `apps/browser` | form filling on allowed sites, not used by the web app |
| `apps/web` | Next.js, Persian first, English at `/en` |
| `packages/py-common` | database, events, sign-in checks |
| `packages/ui` | the components shared by the Resana products |
| `prompts/jooya` | the prompt for the letter and its test |
| `deploy/resana/product.yaml` | what Core knows about Jooya. Core keeps an identical copy |

## Install

Start Resana Core on `http://localhost:8080`. Register [the product](deploy/resana/product.yaml) with the public client `jooya-web`, callback `http://localhost:3340/api/auth/callback` and service client `jooya-api`. The service credential stays on the API side. Configure model providers in Core. The API and web development ports are 9340 and 3340 respectively.

<details>
<summary><strong>Run the private development stack with Docker Compose</strong></summary>

```bash
cp -n .env.example .env
# Set CORE_CLIENT_SECRET and a private random SESSION_SECRET of 32 characters or more.
# Keep storage ports distinct from the Core stack.
export JOOYA_POSTGRES_PORT=5434 JOOYA_VALKEY_PORT=6381
docker compose up -d --build api web
docker compose ps
```

The API starts after its database migration. The two port settings change only the published host ports. If Core uses those ports already, choose two free ones. Let containers reach Core as `http://host.docker.internal:8080` while the browser uses `http://localhost:8080`. A container's localhost points to itself. For this setup leave the source-only Core API and JWKS example lines commented out. See [Compose](compose.yaml) for the additional chat service, search agent, submission worker, relay and consumer. Enable workers only in an environment where their effects are intended. Use `docker compose down` to stop the stack.

</details>

<details open>
<summary><strong>Run from source with Python 3.14, uv, Node 24 and pnpm 12</strong></summary>

Use a private PostgreSQL database with `pg_trgm` and a dedicated Valkey database. Set `DATABASE_URL`, `VALKEY_URL` and `CORE_CLIENT_SECRET` in the backend shell. Start from the repository root.

```bash
uv sync --all-packages --frozen --python 3.14
pnpm install --frozen-lockfile
source .venv/bin/activate
export ENVIRONMENT=development
export CORE_ISSUER=http://localhost:8080 CORE_API_URL=http://localhost:8080
export CORE_CLIENT_ID=jooya-api
export JOOYA_WEB_URL=http://localhost:3340 JOOYA_API_URL=http://localhost:9340
python -m alembic upgrade head
python -m uvicorn jooya_api.main:app --host 127.0.0.1 --port 9340
```

In a second shell supply `SESSION_SECRET` and keep the service credential out of this process.

```bash
export APP_URL=http://localhost:3340 API_INTERNAL_URL=http://127.0.0.1:9340
export OIDC_ISSUER=http://localhost:8080 OIDC_CLIENT_ID=jooya-web
export RESANA_COPILOT_URL=http://localhost:8080/copilot
pnpm --filter web dev --port 3340
```

Visit [Jooya](http://localhost:3340) and check [API readiness](http://localhost:9340/readyz). Scheduled searches require the agent worker. The development API also exposes the chat routes. See the [build and run guide](docs/rules/build-and-run-guide.md).

</details>

Set `JOOYA_AI_ENABLED=false` for the API, chat, workers and web to disable model calls, voice transcription and Copilot in this deployment. Both Compose files pass it to the services. Restart each replica after changing it. A user can still fill out a search manually, manage a profile, export data and delete it. Reading a search from a sentence returns HTTP 503, and chat accepts typed messages with the microphone hidden. The setting defaults to enabled and leaves Core sign-in and independent Core agents unchanged.

<details>
<summary><strong>Give a free reasoning model more room to finish</strong></summary>

Core owns provider credentials and enforces workspace budgets. To increase the completion allowance for one interactive action, set just its environment variable on the Jooya API and restart that process. Leave each variable blank for the normal route and original limit.

| Task | Variable | Normal limit | Allowed override |
| --- | --- | ---: | ---: |
| Cover letter | `JOOYA_AI_LETTER_MAX_TOKENS` | 1,500 | 1,501–4,096 |
| Exact quotes | `JOOYA_AI_QUOTES_MAX_TOKENS` | 700 | 701–4,096 |
| Exclusion rule | `JOOYA_AI_RULE_MAX_TOKENS` | 300 | 301–4,096 |
| Saved search | `JOOYA_AI_SEARCH_MAX_TOKENS` | 500 | 501–4,096 |

For letters, the override requests a complete draft as a JSON object with one text field called `letter`. Choose a free model that supports JSON output on Core’s fast route. Jooya checks the selected language, refuses malformed or duplicate fields and checks the proposed claims against the applicant’s stated facts. The applicant reviews the proposal before saving anything. If the model is unavailable, they can still compose an editable letter from facts they choose.

For quotes, Jooya numbers up to 48 complete source sentences, excludes masked contact details and asks the model to choose only line numbers. Jooya copies the selected words itself. It rejects repeated or unknown numbers and asks for a reload if the source posting changed while the model was reading.

Any override requires Core's free-only endpoint `POST /platform/v1/ai/openai/free/v1/chat/completions`. If Core lacks that endpoint, the model is unavailable, the limit is invalid or the response ends early, Jooya keeps the original data and leaves the task for manual review. It never retries an elevated request through the ordinary endpoint. These variables do not change scheduled searches, chat, or screening answers.

</details>

## Verify a change

Use an isolated test database, a private Core and a test mail sink. Do not point the browser tests at real employers. The [browser tests](apps/web/e2e) read `CORE_URL` and `MAILPIT_URL`. For the optional employer journey use only a synthetic verified organization. Model checks are opt-in with `AI=1`.

```bash
uv run ruff check .
uv run mypy apps packages
uv run pytest
pnpm --filter web exec next typegen
pnpm --filter web typecheck
pnpm lint
pnpm test
pnpm build
```

## Brand

The Jooya visual identity combines an eye and a search lens.

- **Spark of the Eye (Candidate Focus):** Warm Copper (`#FF9A4D`), highlighting candidate agency and intentionality.
- **Search Lens Rim:** Resana Spectrum Gradient (`#FF9A4D` → `#FF5C47` → `#8B5CF6` → `#38BDF8`), representing cross-platform discovery.
- **Lens Handle (Opportunity Connection):** Sky Blue (`#38BDF8`), pointing toward the employer and successful hire.
- **Modular Principle:** Every element maintains optical spacing, harmonizing with the overarching Resana AI design system.

### Asset Inventory

All brand assets are self-contained within the microservice repository under [`brand/`](brand/):

| File | Format | Preview / Purpose |
|---|---|---|
| [`brand/jooya-icon.svg`](brand/jooya-icon.svg) | SVG | Primary bot avatar and application icon on dark canvas. |
| [`brand/jooya-icon-512.png`](brand/jooya-icon-512.png) | PNG (512×512) | High-resolution bitmap icon for mobile home screens and web manifests. |
| [`brand/jooya-mark.svg`](brand/jooya-mark.svg) | SVG | Standalone vector mark without background or framing. |
| [`brand/jooya-logo.svg`](brand/jooya-logo.svg) | SVG | English horizontal logo for light backgrounds. |
| [`brand/jooya-logo-on-dark.svg`](brand/jooya-logo-on-dark.svg) | SVG | English horizontal logo for dark backgrounds. |

> Complete typography specifications, color codes, and usage rules are detailed in [`brand/README.md`](brand/README.md).

## Licence

Proprietary and confidential. Maintained by the Resana AI engineering team.
