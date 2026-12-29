# Tasks: Jooya (جویا) Personal Job Agent MVP

**Feature**: `001-jooya-mvp` | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization, monorepo workspaces, and development environment.

- [X] T001 Initialize repository structure (`apps/web`, `apps/api`, `apps/chat`, `apps/agent`, `apps/apply`, `apps/browser`, `packages/py-common`, `deploy/`) per implementation plan
- [X] T002 [P] Configure Python workspace and dependency management with uv in `pyproject.toml`
- [X] T003 [P] Configure Node.js workspace and pnpm package definitions in `package.json` and `pnpm-workspace.yaml`
- [X] T004 [P] Configure Docker Compose orchestration for local infrastructure (PostgreSQL 18, Valkey 9, Kafka/Redpanda) in `compose.yaml`
- [X] T005 [P] Configure linting, formatting, and type-checking configs in `ruff.toml`, `mypy.ini`, and `packages/ts-config/`
- [X] T006 [P] Create local automation commands (dev, test, lint, compose) in `Makefile`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T007 Initialize Alembic migration environment and configure multi-schema support (`jooya_api`, `jooya_agent`, `jooya_apply`) in `alembic.ini` and `packages/py-common/db/migrations/env.py`
- [X] T008 [P] Implement asynchronous SQLAlchemy 2.1 engine, session factory, and base model in `packages/py-common/db/session.py`
- [X] T009 [P] Implement RFC 9457 `application/problem+json` error models and exception handlers in `packages/py-common/errors.py`
- [X] T010 [P] Implement structured JSON logging using structlog with trace-id propagation in `packages/py-common/logging.py`
- [X] T011 [P] Implement Valkey connection client and stream helper utilities in `packages/py-common/valkey.py`
- [X] T012 [P] Implement Transactional Outbox pattern publisher and idempotent consumer with `processed_events` in `packages/py-common/events/outbox.py`
- [X] T013 [P] Implement Resana OAuth 2.0 / OIDC JWT token validation and Grant checking middleware in `packages/py-common/auth/middleware.py`
- [X] T014 [P] Setup Next.js 16 base application with `@resana/ui`, Tailwind CSS 4 `@theme` configuration, and local fonts in `apps/web/src/app/[locale]/layout.tsx` and `apps/web/src/styles/globals.css`
- [X] T015 [P] Implement three-theme switcher engine (`day`, `night`, `dark-blue`) with anti-FOUC pre-hydration script in `apps/web/src/components/theme-provider.tsx`
- [X] T016 [P] Copy and verify local offline fonts (`IRANYekan` regular/medium/bold and `Cube` regular) in `apps/web/public/fonts/`
- [X] T017 [P] Copy and link official Jooya brand marks (`jooya-mark.svg`, `jooya-logo.svg`, `jooya-icon.svg`) in `apps/web/public/brand/jooya/`

**Checkpoint**: Core foundation ready — database schemas, auth, event outbox, and frontend layout are verified.

---

## Phase 3: User Story 1 - Conversational Onboarding, Confidentiality Blocklist & Autonomy Setting (Priority: P1) 🎯 MVP

**Goal**: Enable seekers to onboard via chat or voice, define criteria, mandate employer blacklists, and select autonomy boundaries.

**Independent Test**: Complete conversational onboarding on Bale/Telegram/Web mock, verify `seekers` status = `active`, verify `blocked_employers` contains target company and domains, and verify summary card reflects `act_with_approval`.

### Tests for User Story 1
- [X] T018 [P] [US1] Unit and contract tests for seeker onboarding and criteria endpoints in `tests/unit/api/test_onboarding.py`
- [X] T019 [P] [US1] Integration tests for blocked employer matching and fuzzy normalization in `tests/integration/test_blocked_employers.py`

### Implementation for User Story 1
- [X] T020 [P] [US1] Create `Seeker` model in `apps/api/jooya_api/models/seeker.py` with columns `id UUID`, `user_id VARCHAR(64) UNIQUE NOT NULL`, `status VARCHAR(32) NOT NULL DEFAULT 'onboarding'`, `autonomy_level VARCHAR(32) NOT NULL DEFAULT 'act_with_approval'`, `daily_cap INTEGER NOT NULL DEFAULT 3`, `digest_time TIME NOT NULL DEFAULT '08:30:00'`, `primary_channel VARCHAR(32) NOT NULL DEFAULT 'bale'`
- [X] T021 [P] [US1] Create `HuntCriteria` model in `apps/api/jooya_api/models/criteria.py` with `target_roles TEXT[] NOT NULL`, `min_salary BIGINT NULLABLE`, `salary_currency VARCHAR(8) NOT NULL DEFAULT 'IRR'`, `cities TEXT[] NOT NULL DEFAULT '{}'`, `remote_preference VARCHAR(32) NOT NULL DEFAULT 'any'`, `min_match_score INTEGER NOT NULL DEFAULT 70`, `version INTEGER NOT NULL`, `is_active BOOLEAN NOT NULL DEFAULT true`
- [X] T022 [P] [US1] Create `BlockedEmployer` model in `apps/api/jooya_api/models/blocked_employer.py` with `employer_name VARCHAR(255) NOT NULL`, `normalized_name VARCHAR(255) NOT NULL INDEX`, `domains TEXT[] NOT NULL DEFAULT '{}'`, `core_company_id VARCHAR(64) NULLABLE`, `is_current_employer BOOLEAN NOT NULL DEFAULT false`
- [X] T023 [P] [US1] Create `UserFact` model in `apps/apply/jooya_apply/models/fact.py` with `category VARCHAR(32) NOT NULL`, `content TEXT NOT NULL`, `source VARCHAR(32) NOT NULL`
- [X] T024 [US1] Implement conversational intake state machine (max 8 questions, resume within 7 days) in `apps/chat/jooya_chat/intake/dialog.py`
- [X] T025 [US1] Implement voice transcription adapter calling Core ASR (`POST /audio/transcriptions`) with 24h audio cleanup in `apps/chat/jooya_chat/voice/transcriber.py`
- [X] T026 [US1] Implement seeker profile, criteria, and blocked employer REST routes in `apps/api/jooya_api/routes/seeker.py`
- [X] T027 [US1] Implement "What I Understood About You" confirmation card generator in `apps/chat/jooya_chat/cards/onboarding_summary.py`
- [X] T028 [US1] Build web onboarding wizard with criteria and blocked company inputs in `apps/web/src/components/onboarding-wizard.tsx`

**Checkpoint**: Seeker can onboard, register blocked companies, set autonomy to `act_with_approval`, and view active status.

---

## Phase 4: User Story 2 - Daily Job Hunt, Match Rationale & Opportunity Triage (Priority: P1)

**Goal**: Execute scheduled job hunts, filter out blacklisted employers, compute grounded match explanations, and deliver actionable opportunity cards.

**Independent Test**: Trigger an automated hunt, confirm blocked employers are 100% excluded, verify strength and gap quotes in delivered cards, and test triage actions ("Prepare", "Dismiss", "Save").

### Tests for User Story 2
- [X] T029 [P] [US2] Unit tests for blocked employer filtering and deduplication logic in `tests/unit/agent/test_hunt_filter.py`
- [X] T030 [P] [US2] Integration tests for scheduled hunt execution and opportunity creation in `tests/integration/test_daily_hunt.py`

### Implementation for User Story 2
- [X] T031 [P] [US2] Create `Opportunity` model in `apps/agent/jooya_agent/models/opportunity.py` with `job_posting_id VARCHAR(128) NOT NULL`, `cluster_key VARCHAR(128) NOT NULL INDEX`, `title VARCHAR(255) NOT NULL`, `company_name VARCHAR(255) NOT NULL`, `match_score INTEGER NOT NULL`, `strengths TEXT[] NOT NULL DEFAULT '{}'`, `gaps TEXT[] NOT NULL DEFAULT '{}'`, `status VARCHAR(32) NOT NULL DEFAULT 'discovered'`, `dismiss_reason VARCHAR(64) NULLABLE`
- [X] T032 [P] [US2] Create `HuntRun` model in `apps/agent/jooya_agent/models/hunt_run.py` with `run_type VARCHAR(32) NOT NULL`, `postings_evaluated INTEGER NOT NULL DEFAULT 0`, `blocked_filtered INTEGER NOT NULL DEFAULT 0`, `opportunities_found INTEGER NOT NULL DEFAULT 0`, `duration_ms INTEGER NOT NULL`
- [X] T033 [US2] Implement job retrieval adapter querying Core `search` and Jaryan APIs in `apps/agent/jooya_agent/hunt/retrieval.py`
- [X] T034 [US2] Implement hard filter engine applying `BlockedEmployer` names/domains and salary floors in `apps/agent/jooya_agent/hunt/filters.py`
- [X] T035 [US2] Implement deduplication cluster key generator (`hash(employer, title, city)`) in `apps/agent/jooya_agent/hunt/dedup.py`
- [X] T036 [US2] Implement match scoring and grounded explanation generator (extracting 2 strength quotes and 1 gap) in `apps/agent/jooya_agent/matching/explainer.py`
- [X] T037 [US2] Implement opportunity triage REST routes (`prepare`, `dismiss`, `save`) in `apps/api/jooya_api/routes/opportunities.py`
- [X] T038 [US2] Build opportunity feed and card interactive triage components in `apps/web/src/components/opportunity-card.tsx`

**Checkpoint**: Daily hunt filters out all blocked postings, generates honest match rationales, and delivers 3-7 opportunities.

---

## Phase 5: User Story 3 - Fact-Locked Application Package Preparation & Approval-First Submission (Priority: P1)

**Goal**: Prepare tailored résumés, cover letters, and screening answers strictly from verified user facts, present editable approval cards, and submit via supported channels.

**Independent Test**: Tap "Prepare", verify all statements trace to `UserFact` IDs, edit the cover letter in the approval card, approve, and verify dispatch via `resana_apply` or email.

### Tests for User Story 3
- [X] T039 [P] [US3] Unit tests for Fact Lock mathematical validator in `tests/unit/apply/test_fact_lock.py`
- [X] T040 [P] [US3] Integration test for approval card decision and submission dispatch in `tests/integration/test_submission_pipeline.py`

### Implementation for User Story 3
- [X] T041 [P] [US3] Create `ApplicationPackage` model in `apps/apply/jooya_apply/models/package.py` with `resume_asset_id VARCHAR(128) NOT NULL`, `cover_letter TEXT NOT NULL`, `screening_answers JSONB NOT NULL DEFAULT '{}'`, `fact_lock_provenance UUID[] NOT NULL`
- [X] T042 [P] [US3] Create `ApplicationSubmission` model in `apps/apply/jooya_apply/models/submission.py` with `channel VARCHAR(32) NOT NULL`, `status VARCHAR(32) NOT NULL DEFAULT 'draft'`, `veto_until TIMESTAMPTZ NULLABLE`, `recipient VARCHAR(255) NOT NULL`, `external_id VARCHAR(128) NULLABLE`
- [X] T043 [P] [US3] Create `ApprovalCard` model in `apps/apply/jooya_apply/models/approval_card.py` with `decision VARCHAR(32) NOT NULL DEFAULT 'pending'`, `edited_payload TEXT NULLABLE`, `decided_at TIMESTAMPTZ NULLABLE`
- [X] T044 [P] [US3] Create `ActionLedger` model in `apps/api/jooya_api/models/action_ledger.py` with `actor VARCHAR(32) NOT NULL`, `action_type VARCHAR(64) NOT NULL`, `target_id VARCHAR(128) NULLABLE`, `channel VARCHAR(32) NULLABLE`, `policy_receipt JSONB NULLABLE`, `details JSONB NOT NULL DEFAULT '{}'`
- [X] T045 [US3] Implement Fact-Locked résumé and cover letter tailoring engine with schema-constrained JSON output in `apps/apply/jooya_apply/fact_lock/compiler.py`
- [X] T046 [US3] Implement interactive missing qualification prompter for chat in `apps/chat/jooya_chat/dialog/gap_prompt.py`
- [X] T047 [US3] Implement submission adapters (`resana_apply`, user email via OAuth, `assisted`) in `apps/apply/jooya_apply/adapters/dispatch.py`
- [X] T048 [US3] Implement approval decision endpoints and action ledger logging in `apps/api/jooya_api/routes/approvals.py`
- [X] T049 [US3] Build interactive Approval Card component with PDF viewer and inline text editor in `apps/web/src/components/approval-card.tsx`

**Checkpoint**: Packages are strictly fact-locked, require human approval by default, and dispatch through verified channels.

---

## Phase 6: User Story 4 - Deterministic Stop & Emergency Queue Purge (Priority: P1)

**Goal**: Provide an instantaneous, pre-LLM lexical `/stop` command that unconditionally purges pending submissions within 5 seconds.

**Independent Test**: Queue an application submission, send `/stop` or "بس کن", verify that all pending submissions become `cancelled` and seeker status switches to `paused` in < 5s.

### Tests for User Story 4
- [X] T050 [P] [US4] Unit tests for lexical stop phrase detection in `tests/unit/chat/test_stop_detector.py`
- [X] T051 [P] [US4] Integration test for emergency stop transaction and queue purge in `tests/integration/test_emergency_stop.py`

### Implementation for User Story 4
- [X] T051 [US4] Implement pre-LLM lexical stop detector for `/stop`, "Stop", and "بس کن" in `apps/chat/jooya_chat/turns/stop_gate.py`
- [X] T052 [US4] Implement atomic database emergency purge query in `apps/apply/jooya_apply/queue/purge.py`
- [X] T053 [US4] Implement `POST /v1/emergency/stop` endpoint and audit logging in `apps/api/jooya_api/routes/emergency.py`
- [X] T054 [US4] Implement frontend emergency stop banner and button with instant pause feedback in `apps/web/src/components/emergency-stop-button.tsx`

**Checkpoint**: Emergency stop aborts queued submissions and pauses the profile in < 5 seconds without LLM reliance.

---

## Phase 7: User Story 5 - Autonomous Submissions within User Rules with Veto Window (Priority: P2)

**Goal**: Enable autonomous applying for high-confidence postings protected by a mandatory 2-hour veto window and cancel notifications.

**Independent Test**: Configure autonomous mode, generate an application passing all criteria, verify the 2-hour countdown notification, test cancelling before expiry, and verify re-checked dispatch after expiry.

### Tests for User Story 5
- [X] T055 [P] [US5] Unit tests for veto window calculation and rule re-verification in `tests/unit/apply/test_veto_window.py`
- [X] T056 [P] [US5] Integration test for background `veto_release` scheduled runner in `tests/integration/test_veto_release_job.py`

### Implementation for User Story 5
- [X] T057 [US5] Implement autonomous rule evaluation engine (match score ≥ threshold, salary floor, daily cap) in `apps/apply/jooya_apply/queue/autonomous_evaluator.py`
- [X] T058 [US5] Implement 2-hour veto window scheduler inserting `application_submission` with `status = 'queued'` and `veto_until = NOW() + 2 hours` in `apps/apply/jooya_apply/queue/veto_queue.py`
- [X] T059 [US5] Implement veto notification sender with instant cancellation button in `apps/chat/jooya_chat/cards/veto_notification.py`
- [X] T060 [US5] Implement background `veto_release` job executing every 60 seconds with safety re-checks in `apps/apply/jooya_apply/queue/veto_worker.py`
- [X] T061 [US5] Build autonomous settings and veto queue management view in `apps/web/src/components/autonomous-settings.tsx`

**Checkpoint**: Autonomous submissions hold for 2 hours with instant cancel controls before re-checked transmission.

---

## Phase 8: User Story 6 - Forwarded Posting & External Link Evaluation (Priority: P2)

**Goal**: Accept forwarded Telegram channel messages or pasted job URLs, parse role requirements within 15 seconds, and provide match analysis.

**Independent Test**: Forward a raw Telegram channel job posting to the bot, verify extracted title and requirements within 15 seconds, and verify assisted apply package creation if contact is a personal ID.

### Tests for User Story 6
- [X] T062 [P] [US6] Unit tests for Telegram forwarded message parsing in `tests/unit/chat/test_forwarded_parser.py`
- [X] T063 [P] [US6] Integration test for forwarded opportunity evaluation pipeline in `tests/integration/test_forwarded_eval.py`

### Implementation for User Story 6
- [X] T064 [US6] Implement Telegram/Bale forwarded post extraction (text, channel source, message ID) in `apps/chat/jooya_chat/forwarding/extractor.py`
- [X] T065 [US6] Implement job URL parser with allowlist domain validation and term-of-service compliance in `apps/agent/jooya_agent/hunt/url_parser.py`
- [X] T066 [US6] Implement personal contact detector routing recruiter IDs to "Assisted Apply" in `apps/apply/jooya_apply/adapters/assisted.py`
- [X] T067 [US6] Build quick URL evaluation and manual job import drawer in `apps/web/src/components/job-import-modal.tsx`

**Checkpoint**: Forwarded posts and links are evaluated in < 15 seconds with assisted apply safety for personal contacts.

---

## Phase 9: User Story 7 - Application Tracking, Polite Follow-Up & Weekly Performance Digest (Priority: P2)

**Goal**: Synchronize application status changes, generate polite 7-day follow-up drafts, and compile Friday weekly analytics reports.

**Independent Test**: Simulate 7 days without reply to verify follow-up draft creation, test status change alerts, and trigger Friday digest compilation.

### Tests for User Story 7
- [X] T068 [P] [US7] Unit tests for 7-day follow-up rule and anti-spam limits in `tests/unit/apply/test_followup.py`
- [X] T069 [P] [US7] Integration test for weekly report generation and funnel calculation in `tests/integration/test_weekly_report.py`

### Implementation for User Story 7
- [X] T070 [US7] Implement CloudEvent listener for `core.application.status_changed` in `apps/api/jooya_api/events/handlers.py`
- [X] T071 [US7] Implement 7-day polite follow-up draft generator (max 1 per application, requiring user approval) in `apps/apply/jooya_apply/followup/scheduler.py`
- [X] T072 [US7] Implement Friday weekly performance digest generator with funnel statistics in `apps/agent/jooya_agent/reporting/weekly_digest.py`
- [X] T073 [US7] Build application tracker table and status timeline in `apps/web/src/components/application-tracker.tsx`

**Checkpoint**: Seekers track live application statuses, receive polite follow-up drafts, and inspect weekly analytics.

---

## Phase 10: User Story 8 - Web Dashboard & Messenger Mini App Management (Priority: P3)

**Goal**: Deliver a responsive, bilingual (Persian RTL / English LTR), multi-themed web dashboard and messenger Mini App.

**Independent Test**: Open `jooya-web`, toggle between `day`, `night`, and `dark-blue` themes, switch between `fa` and `en`, and inspect the action ledger.

### Tests for User Story 8
- [X] T074 [P] [US8] Vitest component tests for theme switcher and i18n providers in `tests/unit/web/test_theme_switcher.test.tsx`
- [X] T075 [P] [US8] Playwright E2E tests for bilingual layout direction and WCAG 2.2 AA contrast in `tests/e2e/test_dashboard_a11y.spec.ts`

### Implementation for User Story 8
- [X] T076 [US8] Implement sticky navigation header with gradient ring branding, theme button, and language switcher in `apps/web/src/components/navigation-bar.tsx`
- [X] T077 [US8] Implement 4-column footer with platform links and legal notice in `apps/web/src/components/footer.tsx`
- [X] T078 [US8] Implement Telegram & Bale Mini App authentication session handler verifying `initData` HMAC in `apps/api/jooya_api/routes/miniapp.py`
- [X] T079 [US8] Implement immutable Action Ledger review table with filter controls in `apps/web/src/components/action-ledger-table.tsx`
- [X] T080 [US8] Implement bilingual dictionaries for all dashboard labels in `apps/web/src/dictionaries/fa.json` and `apps/web/src/dictionaries/en.json`

**Checkpoint**: Web dashboard and Mini Apps render flawlessly across all 3 themes and both languages.

---

## Phase 11: User Story 9 - Headless Browser Form Filling for Allowlisted Domains (Priority: P3)

**Goal**: Automate external web application forms on pre-approved ATS domains using sandboxed Playwright with mandatory approval screenshots.

**Independent Test**: Run browser automation on mock career portal, verify pre-submission screenshot generation, check halt on sensitive questions, and verify receipt capture.

### Tests for User Story 9
- [X] T081 [P] [US9] Unit tests for ATS field mapper and sensitive inquiry detector in `tests/unit/browser/test_form_mapper.py`
- [X] T082 [P] [US9] Integration test for sandboxed browser runner with screenshot generation in `tests/integration/test_browser_runner.py`

### Implementation for User Story 9
- [X] T083 [US9] Implement sandboxed headless Chromium runner with disposable context in `apps/browser/jooya_browser/runner/sandbox.py`
- [X] T084 [US9] Implement deterministic ATS field mapper with fallback label analysis in `apps/browser/jooya_browser/runner/field_mapper.py`
- [X] T085 [US9] Implement pre-submission and receipt screenshot capturer with credential masking in `apps/browser/jooya_browser/runner/screenshots.py`
- [X] T086 [US9] Implement CAPTCHA and third-party login wall detector converting tasks to Assisted Apply in `apps/browser/jooya_browser/runner/captcha_guard.py`

**Checkpoint**: External ATS forms fill accurately on allowlisted domains with mandatory visual pre-approval screenshots.

---

## Phase 12: User Story 10 - MCP Tool Server Integration (Priority: P3)

**Goal**: Expose safe MCP tools (`list_jooya_opportunities`, `get_jooya_stats`, `pause_jooya`) for auxiliary assistants while restricting unauthorized execution.

**Independent Test**: Invoke MCP tools via test client, verify data returned for read tools, verify emergency halt for `pause_jooya`, and verify 403 on autonomous submission attempts.

### Tests for User Story 10
- [X] T087 [P] [US10] Contract tests for MCP server endpoints and tool schemas in `tests/contract/test_mcp_tools.py`

### Implementation for User Story 10
- [X] T088 [US10] Implement MCP server mounted at `/mcp` with read tools (`list_jooya_opportunities`, `get_jooya_stats`) in `apps/api/jooya_api/mcp/server.py`
- [X] T089 [US10] Implement `pause_jooya` safety brake tool executing immediate queue purge in `apps/api/jooya_api/mcp/tools/pause.py`
- [X] T090 [US10] Implement authority gateway enforcement rejecting resume and autonomous submission actions via MCP in `apps/api/jooya_api/mcp/guards.py`

**Checkpoint**: MCP tools provide secure auxiliary access and emergency brake controls.

---

## Phase 13: Polish & Cross-Cutting Concerns

**Purpose**: Container hardening, Helm packaging, GitOps configuration, and final validation.

- [X] T091 [P] Build hardened multi-stage Dockerfiles (`python.Dockerfile` and `next.Dockerfile`) with unprivileged non-root user (UID 10001) in `deploy/docker/`
- [X] T092 [P] Create Helm chart depending on `resana-service: ~3.0.0` with Gateway API `HTTPRoute` in `deploy/helm/jooya/`
- [X] T093 [P] Configure Kubernetes NetworkPolicies (default-deny egress) and Pod Security Standards restricted profiles in `deploy/helm/jooya/templates/`
- [X] T094 [P] Generate architecture diagrams in CI using Python `diagrams` in `docs/diagrams/architecture.py`
- [X] T095 [P] Capture light, dark, and dark-blue dashboard screenshots for documentation in `docs/media/`
- [X] T096 Run full end-to-end verification suite following `quickstart.md`

---

## Dependencies & Execution Order

```mermaid
graph TD
    Phase1[Phase 1: Setup] --> Phase2[Phase 2: Foundational]
    Phase2 --> US1[US1: Onboarding & Blocklist - P1]
    US1 --> US2[US2: Job Hunt & Rationale - P1]
    US2 --> US3[US3: Fact Lock & Submission - P1]
    US1 --> US4[US4: Emergency Stop - P1]
    US3 --> US5[US5: Autonomous & Veto - P2]
    US2 --> US6[US6: Forwarded Posts - P2]
    US3 --> US7[US7: Tracking & Follow-up - P2]
    Phase2 --> US8[US8: Web Dashboard - P3]
    US3 --> US9[US9: Browser Form Filling - P3]
    US4 --> US10[US10: MCP Tools - P3]
    US1 & US2 & US3 & US4 & US5 & US6 & US7 & US8 & US9 & US10 --> Polish[Phase 13: Polish & Cross-Cutting]
```

---

## Parallel Execution Opportunities

- **Phase 1 (Setup)**: Tasks T002, T003, T004, T005, T006 can all be executed concurrently.
- **Phase 2 (Foundational)**: Tasks T008 through T017 can be executed concurrently once T007 initializes the migration scaffold.
- **Phase 3 (US1)**: Models T020 through T023 and tests T018, T019 run in parallel before services T024-T028.
- **Phase 4 (US2)**: Models T031, T032 and tests T029, T030 run in parallel before pipelines T033-T038.
- **Phase 5 (US3)**: Models T041 through T044 and tests T039, T040 run in parallel before compiler T045-T049.

---

## Implementation Strategy

### 1. MVP Milestone (Weeks 1–4)
Focus strictly on **Phase 1, Phase 2, and User Stories 1 through 4**:
- Seeker can onboard on Bale, Telegram, or Web.
- Current employer and affiliate blocklist is strictly enforced.
- Daily hunt proposes matched opportunities with strength quotes and gap warnings.
- Fact-locked application packages are generated and submitted with user approval.
- Deterministic `/stop` guarantees instant queue cancellation in < 5 seconds.

### 2. General Availability Milestone (Weeks 5–8)
Layer on **User Stories 5 through 8**:
- 2-hour veto window for autonomous submissions.
- Forwarded Telegram posts and URLs.
- 7-day polite follow-ups and Friday analytics reports.
- Comprehensive web dashboard with all three themes.

### 3. Extended Capabilities Milestone (Weeks 9–12)
Complete **User Stories 9, 10, and Polish**:
- Headless browser form filling on allowlisted ATS portals.
- MCP tool server integration.
- Production Helm chart deployment with Argo CD.
