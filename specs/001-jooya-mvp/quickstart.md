# Quickstart & Verification Guide: Jooya (جویا) Personal Job Agent MVP

**Feature**: `001-jooya-mvp`
**Date**: 2026-10-14
**Status**: Ready for Validation

---

## 1. Prerequisites & Environment Setup

Ensure the following runtimes and tools are installed:
- **Python**: Version 3.14+ managed with `uv` (0.12+)
- **Node.js**: Version 24+ LTS managed with `pnpm` (12+)
- **Docker & Docker Compose**: OCI compliant container engine
- **Make**: Standard GNU Make or PowerShell equivalents

### Clone & Install Dependencies
```bash
# Backend dependencies (uv workspace)
uv sync

# Frontend dependencies (pnpm workspace)
pnpm install
```

### Start Local Infrastructure (PostgreSQL, Valkey, Kafka)
```bash
docker compose up -d postgres valkey kafka
```

### Run Database Migrations
```bash
uv run alembic upgrade head
```

---

## 2. Running Services Locally

You can run individual services or use Docker Compose for full-stack orchestration:

```bash
# 1. Start Jooya Web (Next.js 16 Dashboard)
pnpm --filter @resana/jooya-web dev
# Accessible at http://localhost:3000

# 2. Start Jooya API (FastAPI backend + MCP server)
uv run python -m jooya_api
# Accessible at http://localhost:9340/docs and http://localhost:8000/mcp

# 3. Start Jooya Chat Gateway (Telegram & Bale webhooks)
uv run python -m jooya_chat
# Accessible at http://localhost:9341

# 4. Start Jooya Agent & Hunt Worker
uv run python -m jooya_agent

# 5. Start Jooya Apply Worker
uv run python -m jooya_apply
```

---

## 3. Automated Test Suites Execution

Execute all testing tiers according to Principle V of the Constitution:

```bash
# Unit & Domain Logic Tests (Target: ≥ 85% coverage)
uv run pytest tests/unit --cov=apps --cov-report=term-missing

# Vitest UI Component & Theme Tests (Target: ≥ 80% coverage)
pnpm test:ui

# Integration Tests (Testcontainers with PostgreSQL 18, Valkey, Kafka)
uv run pytest tests/integration

# OpenAPI Contract Testing (Schemathesis: zero 5xx or schema mismatches)
uv run schemathesis run http://localhost:9340/v1/openapi.json --checks all

# End-to-End User Flow & A11y Tests (Playwright bilingual + axe-core)
pnpm test:e2e
```

---

## 4. End-to-End Validation Scenarios

### Scenario A: Conversational Onboarding & Mandatory Blacklist Verification
1. Open the web chat at `http://localhost:3000/chat` or send `/start` to the Bale mock bot.
2. Complete intake: Set target role to *"Senior Financial Analyst"*, salary floor to *"40,000,000 Toman"*, and current company to *"Digikala"*.
3. **Verify**:
   - `jooya_api.blocked_employers` contains *"Digikala"* and associated domain `digikala.com`.
   - Seeker autonomy is confirmed as `act_with_approval` with a daily cap of 3.
   - Profile state transitions from `onboarding` to `active`.

### Scenario B: Daily Job Hunt & Fact-Locked Opportunity Matching
1. Trigger an on-demand hunt via API: `POST /v1/opportunities/hunt/run`.
2. Inspect proposed opportunities in the dashboard or chat.
3. **Verify**:
   - Zero postings from *Digikala* or affiliated domains appear in the results.
   - Each proposed opportunity card displays two strength quotes from the job posting and clearly highlights missing qualifications.
   - Overall match score reflects mathematical coverage without hallucinated assertions.

### Scenario C: Application Package Preparation & Approval-First Flow
1. Select "Prepare" on an active opportunity card.
2. The agent compiles the tailored résumé and cover letter.
3. **Verify**:
   - Every qualification listed in the tailored package links to an active `UserFact` record in `jooya_apply.user_facts`.
   - An interactive `ApprovalCard` appears with an editable cover letter preview and PDF link.
   - Tapping "Approve" dispatches the application via the selected channel (`resana_apply` or OAuth email), increments the daily submission counter, and writes an immutable record to `jooya_api.action_ledger`.

### Scenario D: Deterministic `/stop` & Queue Purge Test
1. In autonomous mode, queue an application with a 2-hour veto window (`status = 'queued'`).
2. Send `/stop` or "بس کن" in chat, or invoke `POST /v1/emergency/stop`.
3. **Verify**:
   - Response arrives in < 5 seconds.
   - Seeker status switches to `paused`.
   - The queued submission status immediately updates to `cancelled`.
   - Background release jobs skip the cancelled submission with zero outward transmission.
