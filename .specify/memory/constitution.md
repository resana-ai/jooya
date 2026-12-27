<!--
Sync Impact Report:
- Version change: None (Initial adoption) → 1.0.0
- List of modified principles:
  * Initial ratification: Core Principles I through V established.
- Added sections:
  * Core Principles (I. User Sovereignty & Approval-First, II. Fact-Locked Authenticity & Zero Hallucination, III. Full-Stack Operational Completeness, IV. Iran-First Accessibility & Universal Design, V. Multi-Tier Quality Gates & Rigorous DoD)
  * Architecture & Engineering Standards (Stack & Component Topology, Data Persistence & Outbox, Resana Core Integration, Container & Kubernetes Hardening)
  * Development Workflow & Quality Gates (Source Control & Release, Zero-Downtime DB Evolutions, Definition of Done & Beauty Standard)
  * Governance
- Removed sections:
  * None.
- Follow-up TODOs:
  * None.
-->

# Jooya (جویا) Constitution

## Core Principles

### I. User Sovereignty, Approval-First & Absolute Agency Protection (Non-Negotiable)
Jooya exists to serve busy, employed, and focused job seekers by automating the toil of job hunting while keeping ultimate decision authority strictly in human hands.
- **Approval-First by Default**: The system MUST operate in `act_with_approval` mode by default. Every outward application package (tailored résumé, cover letter, screening answers) MUST be presented to the user with an editable payload card before submission.
- **Absolute Prohibition of Critical Actions**: The agent MUST NEVER execute any `critical` action under any circumstances, including accepting or declining job offers, signing legal or employment contracts, committing to salary terms, transferring financial funds, or transmitting government identity or banking credentials. Such decisions belong exclusively to the human user.
- **Deterministic Stop & Instant Queue Cancellation**: The system MUST detect `/stop`, the "stop" interface button, and cancellation phrases (e.g., "بس کن", "stop") through a deterministic lexical gate evaluated prior to LLM execution. Triggering stop MUST immediately halt active agent runs and purge all pending submissions from the PostgreSQL submission queue within 5 seconds.
- **Autonomous Submissions Guarded by Veto Window**: When the user explicitly activates `autonomous_within_limits`, submissions MUST be queued for a minimum 2-hour veto window (`veto_until`). The user MUST receive real-time notifications with an instant cancellation control. The engine MUST re-verify all rules (daily cap, blocklist, active posting status, global kill switch) at the exact moment of veto release before transmitting.
- **Mandatory Employer Blocklist from Day One**: To protect employed professionals, the onboarding flow MUST explicitly prompt for current and previous employers, including affiliate corporate entities and parent email domains. Matches against the blocklist MUST unconditionally disqualify postings from hunting, evaluation, and application.

### II. Fact-Locked Authenticity & Zero Hallucination (Truth Over Volume)
Jooya rejects mass-application spam and synthetic exaggerations. Job applications represent the user's personal integrity and legal representation.
- **Strict Fact Lock Enforcement**: Every bullet point, skill statement, and qualification included in a tailored résumé or cover letter MUST be mathematically derived from verified candidate facts registered in the user's base résumé or answer bank. The agent MUST NOT invent, interpolate, or embellish candidate experience.
- **Prompt Verification for Gaps**: Whenever a target job posting requires a qualification absent from the candidate's profile, the agent MUST explicitly query the user in chat (e.g., "Have you worked with Power BI?") rather than fabricating an answer or assuming competence.
- **Channel-Appropriate Compliance**: The system MUST honor each employer's declared application instructions. Submissions MUST execute strictly via supported channels: Resana profile apply (`resana_apply`), authenticated email from the user's connected mailbox (`email`), or assisted apply packages handed to the user (`assisted`). The system MUST NEVER attempt CAPTCHA bypassing, unauthorized ATS automation, scraping behind authenticated paywalls, or messaging individual recruiters' personal accounts.
- **Assistant Disclosure Standard**: Where employer policies or channel terms require disclosure of AI assistance, Jooya MUST append a transparent, standardized disclosure notice to the application payload.

### III. Full-Stack Operational Completeness & End-to-End Functionality (Non-Negotiable)
Jooya is an independent, production-grade microservice within the Resana Talent suite. It MUST be delivered as a fully functioning, end-to-end operational software product.
- **Complete Multi-Tier Implementation**: All architectural layers MUST be fully implemented and wired together: the web dashboard (`jooya-web`), public and internal REST/WebSocket API (`jooya-api`), conversational messaging gateway (`jooya-chat`), autonomous planning worker (`jooya-agent`), application delivery worker (`jooya-apply`), and sandboxed form runner (`jooya-browser`). Stubbed, mock-only, or orphaned components in production paths are prohibited.
- **Seamless Database and Cache Integration**: The backend services MUST maintain active, asynchronous database connections to PostgreSQL via SQLAlchemy 2.1 and asyncpg across dedicated schemas (`jooya_api`, `jooya_agent`, `jooya_apply`), supported by CloudNativePG connection poolers. Ephemeral state, rate limiting, and conversational turn queues MUST connect reliably to Valkey clusters.
- **Transactional Outbox Event Streaming**: Cross-service state transitions MUST be preserved transactionally in PostgreSQL outbox tables and dispatched to Kafka/Redpanda as CloudEvents, ensuring zero lost updates, guaranteed at-least-once delivery, and consumer idempotency via `processed_events` logging.
- **Standardized RFC 9457 Error Architecture**: Every API endpoint MUST produce standard `application/problem+json` error structures featuring localized bilingual titles, machine-readable problem slugs, and distributed trace IDs.

### IV. Iran-First Accessibility, Multi-Channel Engagement & Universal Design
Jooya is engineered for seamless execution under Iranian internet conditions, domestic messaging platforms, and localized calendars.
- **Domestic Messaging Dominance**: The primary conversational interface MUST operate natively on Telegram and Bale, supporting conversational text and Persian voice messaging. Voice messages up to 3 minutes MUST be transcribed via ASR with p95 latency under 6 seconds, and raw audio files MUST be purged within 24 hours. Telegram and Bale Mini Apps MUST authenticate using cryptographic HMAC validation of `initData` with 15-minute session lifetimes.
- **Self-Contained Offline Assets**: Web applications MUST serve all fonts, styles, icons, and brand graphics directly from local storage (`/public/fonts`, `/public/brand/jooya`). Dependency on blocked CDNs or external Google Fonts is strictly prohibited.
- **Jalali Calendar & Working Hours**: Scheduling algorithms, daily digests, and weekly reports MUST align with the Iranian solar calendar (Jalali) and standard Iranian business cycles (Saturday through Wednesday, 08:30 Asia/Tehran default hunt window), observing national holidays and quiet hours.
- **Resana Design System & Multi-Theme Standard**: Client interfaces MUST implement exactly three first-class themes (`day`, `night`, `dark-blue`) controlled via the `data-theme` attribute on `<html>`. Layouts MUST follow RTL-first semantics with mirrored directional icons, sticky glassmorphic navigation headers, 4-column structured footers, and WCAG 2.2 AA contrast compliance.

### V. Multi-Tier Quality Gates, Contract Testing & Rigorous DoD (Non-Negotiable)
System reliability, user privacy, and algorithmic safety are safeguarded by continuous automated test pipelines.
- **Comprehensive Testing Coverage**: All merged code MUST satisfy strict testing thresholds:
  - Unit Tests: Python domain logic coverage ≥ 85% (pytest + Hypothesis); TypeScript UI coverage ≥ 80% (Vitest + Testing Library).
  - Integration Tests: Real persistence, caching, and event routing verified via Testcontainers (PostgreSQL 18, Valkey 9, Redpanda Kafka).
  - Contract Testing: OpenAPI specifications validated using Schemathesis (zero 5xx responses or schema discrepancies) and breaking change detection via `oasdiff`.
  - End-to-End & Accessibility: Playwright test suites executing complete bilingual user flows (Persian and English) across mobile and desktop viewports, paired with automated `axe-core` accessibility audits.
- **Golden AI Evaluations**: No prompt change (`prompts/jooya/*`) or model update may deploy without passing automated evaluation suites verifying 100% fact-lock compliance across 500 golden packages and zero unauthorized actions against 100 prompt-injection red-team scenarios.
- **Absolute Golden Rules**: No merge without green CI; deployment is GitOps-only via Argo CD; only signed images from GHCR deploy to Kubernetes under restricted Pod Security Standards.

## Architecture & Engineering Standards

### 1. Technology Stack & Component Topology
All services under the `jooya` repository strictly adhere to the Resana Engineering Standard:
- **`apps/web` (`jooya-web`)**: Next.js 16 (React 19, TypeScript 7, Tailwind CSS 4, `@resana/ui`, standalone output). Provides the seeker dashboard, approval inbox, live application tracking, criteria management, and messenger Mini App views.
- **`apps/api` (`jooya-api`)**: Python 3.14 + FastAPI 0.142 + Pydantic 2.13 + SQLAlchemy 2.1 (async) + Uvicorn. Exposes REST endpoints (`/v1/*`) and MCP server tools (`/mcp`), validates authentication and grants, executes transactional outbox publishing, and serves seeker configurations.
- **`apps/chat` (`jooya-chat`)**: Python 3.14 + FastAPI. Manages webhook integrations for Telegram and Bale bots, web chat WebSocket streams, voice transcription ingestion, message deduplication by `update_id`, and turn-queue serialization via Valkey Streams.
- **`apps/agent` (`jooya-agent` & `jooya-hunt`)**: Python 3.14 worker running on Core `agents` runtime. Executes daily hunt pipelines, job search filtering, deduplication against Jaryan cluster keys, matching evaluation with Core `matching`, and LLM-assisted match rationale synthesis.
- **`apps/apply` (`jooya-apply`)**: Python 3.14 worker managing application package assembly (tailored résumé, cover letter, screening answers), fact-lock validation, daily submission quota enforcement, and channel dispatch adapters (`resana_apply`, `email`, `assisted`).
- **`apps/browser` (`jooya-browser`)**: Python 3.14 worker controlling sandboxed headless Chromium (Playwright) for allowlisted external web forms, enforcing visual screenshot generation, mandatory user pre-approval, and strict domain egress boundaries.

### 2. Data Persistence, Isolation & Transactions
- **Database Schema Isolation**: Jooya utilizes a dedicated CloudNativePG PostgreSQL cluster (`jooya-pg`) containing isolated logical schemas (`jooya_api`, `jooya_agent`, `jooya_apply`). Direct cross-schema table queries without API or event boundaries are prohibited.
- **Transactional Outbox Architecture**: Domain events (`jooya.application.created`, `jooya.package.prepared`, `jooya.hunt.completed`) MUST be written to the `outbox` table within the same database transaction that mutates entity state, then forwarded to Kafka asynchronously.
- **Idempotent Message Processing**: All event consumers MUST record incoming CloudEvent IDs in a `processed_events` table with a minimum 7-day retention window to ensure strict idempotency across network retries.
- **Valkey Caching & State Management**: Ephemeral rate limits, per-user 4-second message turn buffers, idempotency keys (24-hour TTL), and daily submission counters MUST reside in Valkey.

### 3. Resana Core Integration & Boundary Contracts
- **Decoupled Platform Architecture**: Jooya remains an independent microservice that connects to Resana Core platform capabilities without duplicating core infrastructure:
  - Identity & Access: Authentication via Resana OAuth/OIDC tokens; permissions verified via explicit, revocable Grants in Core `consent`.
  - Search & Matching: Raw job discovery retrieved from Core `search` (supplemented by Jaryan); candidate-job compatibility scored via Core `matching`.
  - Communications: System notifications, transactional SMS, and WhatsApp messaging dispatched through Core `comms`.
  - Metering & Billing: Subscription quotas and extra application overages metered via Core `billing` using `jooya.submission` usage events.
  - File Storage: Base résumés, tailored PDFs, and application attachments stored and virus-scanned in Core `files`.
  - Agent Runtime: Agent definitions, authority policies, memory storage, and action ledgers governed through Core `agents`.
- **Policy Enforcement Gateway**: Every outbound submission and external communication MUST pass policy verification against Core (`POST /platform/v1/policies/check`).

### 4. Container & Kubernetes Hardening
- **Hardened OCI Container Images**: All services MUST build using multi-stage Dockerfiles (`deploy/docker/python.Dockerfile` and `deploy/docker/next.Dockerfile`), run as unprivileged non-root user (UID/GID 10001), enforce `readOnlyRootFilesystem: true` with ephemeral `/tmp` volume mounts, drop all Linux capabilities, and generate SBOM and provenance attestations.
- **Kubernetes 1.37 Hardening**: Workloads MUST deploy via Helm chart `deploy/helm/jooya` (deriving from library chart `resana-service ~3.0.0`) under Pod Security Standards `restricted` mode, governed by Gateway API `HTTPRoute`, HPA/KEDA autoscaling, PodDisruptionBudgets, and `default-deny` NetworkPolicies.

## Development Workflow & Quality Gates

### 1. Source Control & Release Governance
- **Trunk-Based Delivery**: All development flows through short-lived feature branches into `main` via squash merges with Conventional Commit syntax (`feat:`, `fix:`, `docs:`, `perf:`).
- **Automated Versioning**: Semantic versioning and changelog updates are automated via `release-please`. Helm chart and container image tags MUST remain synchronized with the application release version.
- **GitOps Promotion**: Staging and production cluster states are reconciled strictly through Argo CD tracking `resana-ai/gitops`. Direct cluster modifications via `kubectl` are prohibited.

### 2. Zero-Downtime Database Evolutions
- **Expand-Migrate-Contract Pattern**: All database schema alterations MUST follow the three-phase lifecycle:
  1. *Expand*: Add new columns or tables as nullable or default-valued without breaking active services.
  2. *Migrate*: Deploy new service versions reading from both and populating new structures asynchronously.
  3. *Contract*: Deprecate and drop obsolete database structures in subsequent release cycles.
- **PreSync Migration Jobs**: Alembic migrations MUST execute within Argo CD `PreSync` hooks prior to triggering rolling pod updates.

### 3. Definition of Done (DoD) & Visual Standards
A feature or user story is considered complete ONLY when:
- **Full-Stack Functional Wiring**: Frontend, API, workers, and database interactions are completely integrated and verified working end-to-end.
- **Design System Fidelity**: All user interfaces strictly conform to `@resana/ui`, the Resana color palette (Copper `#FF9A4D`, Red-Copper `#FF5C47`, Violet `#8B5CF6`, Sky `#38BDF8`), custom fonts (`IRANYekan` and `Cube`), and all three theme modes (`day`, `night`, `dark-blue`).
- **Complete Test Suite**: All unit, integration, OpenAPI contract, and accessibility checks pass with green CI.
- **Documentation & Screenshots**: README, architecture diagrams, runbooks, and light/dark theme screenshots are updated.

## Governance

- **Supremacy & Precedence**: This Constitution is the primary architectural and operational contract for `resana-ai/jooya`. In the event of ambiguity or conflict, precedence is ordered as: Constitution > Resana Engineering Handbook (`engineering-handbook.md`) > Product Specification (`specs/spec.md`) > Local Code Implementations.
- **Amendment Procedure**: Amendments to this Constitution require a documented pull request articulating the operational rationale, an evaluation of backwards compatibility across existing data schemas and agent playbooks, an explicit semantic version bump, and mandatory review by lead maintainers.
- **Semantic Versioning Policy**:
  - MAJOR version bumps indicate backwards-incompatible governance changes, principle removals, or fundamental shifts in autonomy boundaries.
  - MINOR version bumps indicate added principles, expanded architectural sections, or enhanced quality gates.
  - PATCH version bumps indicate wording refinements, non-semantic clarifications, and typo fixes.
- **Compliance Auditing**: Every pull request, automated CI workflow, and code review MUST verify adherence to these principles before merge approval.

**Version**: 1.0.0 | **Ratified**: 2026-10-14 | **Last Amended**: 2026-10-14
