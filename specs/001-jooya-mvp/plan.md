# Implementation Plan: Jooya (جویا) Personal Job Agent MVP

**Branch**: `001-jooya-mvp` | **Date**: 2026-10-14 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/001-jooya-mvp/spec.md`

---

## Summary

Jooya MVP implements the full-stack personal AI job agent for Iranian and remote job seekers. The system executes daily job hunts from Resana Core and Jaryan, filters against a mandatory current employer blocklist, scores compatibility with explicit strength quotes and gap warnings, compiles tailored application packages strictly derived from verified user facts (strict Fact Lock), presents interactive approval cards, and dispatches applications via supported channels (`resana_apply`, user email, or assisted apply). The architecture is fully complete across all tiers: Next.js 16 dashboard (`jooya-web`), FastAPI backend (`jooya-api`), conversational gateway (`jooya-chat`), planning worker (`jooya-agent`/`jooya-hunt`), application worker (`jooya-apply`), and sandboxed browser worker (`jooya-browser`), adhering strictly to the Resana Engineering Handbook and Constitution.

---

## Technical Context

**Language/Version**: Python 3.14 (Backend and Workers), TypeScript 7 / Node.js 24 LTS (Frontend)

**Primary Dependencies**: 
- Backend: FastAPI 0.142, Pydantic 2.13, SQLAlchemy 2.1 (async), Uvicorn 0.54, aiokafka 0.14, structlog 26.1, MCP Python SDK
- Frontend: Next.js 16.3, React 19.3, Tailwind CSS 4.3, `@resana/ui`, Lucide React, Motion 13

**Storage**: 
- Relational: PostgreSQL 18 via CloudNativePG (`jooya-pg`) with isolated schemas (`jooya_api`, `jooya_agent`, `jooya_apply`)
- Cache/Turn Buffers: Valkey 9
- Streaming: Kafka / Redpanda (KRaft) with transactional outbox and CloudEvents

**Testing**: 
- Unit: pytest + pytest-cov + Hypothesis (Python ≥ 85% coverage), Vitest + React Testing Library (TypeScript ≥ 80% coverage)
- Integration: Testcontainers (PostgreSQL 18, Valkey 9, Redpanda Kafka)
- Contract: Schemathesis (zero 5xx responses or schema discrepancies) and `oasdiff`
- E2E & A11y: Playwright test suites (Persian RTL & English LTR) + `axe-core`

**Target Platform**: Kubernetes 1.37 under Pod Security Standards `restricted` mode, Gateway API `HTTPRoute`, Argo CD GitOps

**Project Type**: Multi-component microservice repository (`apps/web`, `apps/api`, `apps/chat`, `apps/agent`, `apps/apply`, `apps/browser`)

**Performance Goals**: 
- Inbound chat first response: p95 < 3s
- 60s voice message transcription (ASR): p95 < 6s
- API read/write operations: p95 < 300ms / 800ms
- Emergency stop `/stop` queue cancellation: ≤ 5s
- Forwarded posting evaluation: p95 < 15s

**Constraints**: 
- Strict Fact Lock: 100% mathematical provenance of tailored résumé/letter statements to verified `UserFact` records
- Approval-First: Default `act_with_approval` for all outward submissions
- Absolute prohibition of critical actions (accepting/declining offers, contract signing, funds transfer)
- Iran-First: 100% self-contained local fonts (`IRANYekan`, `Cube`), Jalali calendar alignment, 3 themes (`day`, `night`, `dark-blue`)

**Scale/Scope**: 5,000+ daily active seekers, 50,000 daily posting evaluations, 2,000 weekly applications dispatched

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Core Principle Compliance
- **✓ Principle I: User Sovereignty & Approval-First**: Default `act_with_approval` operational mode; absolute prohibition of critical actions; deterministic pre-LLM lexical `/stop` purging queued records in < 5s; mandatory employer blocklist enforced from day one.
- **✓ Principle II: Fact-Locked Authenticity & Zero Hallucination**: Every generated statement links to active `UserFact` records; missing requirements trigger interactive user inquiries in chat rather than hallucination; channel compliance strictly enforced (no CAPTCHA bypass).
- **✓ Principle III: Full-Stack Operational Completeness**: Standalone microservice delivering all tiers (`apps/web`, `apps/api`, `apps/chat`, `apps/agent`, `apps/apply`, `apps/browser`); active PostgreSQL schemas, Valkey turn queues, and transactional outbox event streams.
- **✓ Principle IV: Iran-First Accessibility & Universal Design**: Telegram and Bale bots with Persian voice transcription (ASR < 6s, audio deleted < 24h); self-hosted local fonts (`IRANYekan`, `Cube`); Jalali calendar scheduling; 3 themes (`day`, `night`, `dark-blue`) with RTL-first layout.
- **✓ Principle V: Multi-Tier Quality Gates & Rigorous DoD**: Multi-tier test pipelines (pytest ≥ 85%, Vitest ≥ 80%, Testcontainers, Schemathesis, Playwright bilingual + axe A11y, golden AI evaluations); GitOps-only deployment via Argo CD.

**GATE STATUS: PASSED** — All constitutional principles and architecture standards fully satisfied.

---

## Project Structure

### Documentation & Specification Artifacts
```text
specs/001-jooya-mvp/
├── plan.md              # Implementation Plan (this document)
├── research.md          # Architecture decisions & research findings
├── data-model.md        # Database schemas, entity models & state machines
├── quickstart.md        # End-to-end setup & runnable verification scenarios
├── contracts/
│   ├── openapi.yaml     # REST API OpenAPI 3.1 specification
│   ├── mcp-tools.json   # MCP tool contracts (/mcp)
│   └── cloudevents.json # Published and consumed CloudEvents specifications
└── checklists/
    └── requirements.md  # Specification quality checklist
```

### Source Code Repository Layout
```text
jooya/
├── apps/
│   ├── web/                     # Next.js 16 Dashboard & Mini App
│   │   ├── src/app/[locale]/    # Bilingual routes (fa/en)
│   │   ├── src/components/      # UI components (@resana/ui, 3 themes)
│   │   ├── public/fonts/        # Self-hosted fonts (IRANYekan, Cube)
│   │   └── public/brand/jooya/  # Jooya brand SVGs and icons
│   ├── api/                     # FastAPI Service & MCP Server
│   │   ├── jooya_api/routes/    # REST endpoints (/v1/*)
│   │   ├── jooya_api/mcp/       # MCP tools (/mcp)
│   │   └── jooya_api/models/    # SQLAlchemy models (jooya_api schema)
│   ├── chat/                    # Messaging Gateway (Telegram, Bale, Web)
│   │   ├── jooya_chat/webhooks/ # Telegram & Bale webhook receivers
│   │   ├── jooya_chat/voice/    # ASR voice transcription integration
│   │   └── jooya_chat/turns/    # Valkey Stream turn queue serialization
│   ├── agent/                   # Agent Brain & Daily Hunt Worker
│   │   ├── jooya_agent/hunt/    # Job retrieval, deduplication & ranking
│   │   └── jooya_agent/matching/# Match strengths & gap explanation
│   ├── apply/                   # Application Assembly & Submission Worker
│   │   ├── jooya_apply/fact_lock/ # Fact Lock verification engine
│   │   ├── jooya_apply/adapters/  # resana_apply, email, assisted adapters
│   │   └── jooya_apply/queue/     # 2-hour veto window & release jobs
│   └── browser/                 # Headless Chromium Sandbox Worker
│       └── jooya_browser/runner/  # Playwright ATS form runner & screenshots
├── packages/
│   ├── py-common/               # Shared Python library (events, telemetry, auth)
│   └── ts-config/               # Shared TypeScript and ESLint configuration
├── deploy/
│   ├── docker/
│   │   ├── python.Dockerfile    # Hardened non-root Python 3.14 container
│   │   └── next.Dockerfile      # Multi-stage Next.js standalone container
│   └── helm/jooya/              # Helm chart depending on resana-service ~3.0.0
├── tests/
│   ├── unit/                    # pytest unit & domain logic tests
│   ├── integration/             # Testcontainers PostgreSQL, Valkey, Kafka tests
│   ├── contract/                # Schemathesis OpenAPI contract tests
│   └── e2e/                     # Playwright bilingual UI & accessibility tests
├── compose.yaml                 # Complete local development orchestration
├── pyproject.toml               # Python dependencies and uv workspace
├── package.json                 # Node.js dependencies and pnpm workspace
└── Makefile                     # Developer workflow automation commands
```

---

## Complexity Tracking

| Architectural Choice | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| **Multi-Worker Topology (`agent`, `apply`, `browser`)** | Isolation of concerns and security sandboxing; browser automation requires headless Chromium with restricted egress, while apply requires high-integrity transactional queues. | Monolithic background worker would expose the entire worker process to browser sandbox vulnerabilities and uncoordinated thread contention. |
| **Three Schema Isolation (`jooya_api`, `jooya_agent`, `jooya_apply`)** | Prevents cross-module data coupling and enforces domain boundaries within CloudNativePG. | Single flat schema encourages tight coupling where API queries internal agent memory tables directly rather than via contracts. |
| **Valkey Stream Turn Queue** | Serializes conversational turns across Telegram, Bale, and Web chat with a 4-second debounce. | Direct synchronous webhook execution causes duplicate agent runs and race conditions when users send rapid bursts of messages. |
| **Strict Fact Lock Provenance Hashes** | Guarantees zero hallucinations in candidate materials submitted to real employers. | Post-hoc LLM critique prompts frequently miss subtle fabrications and exaggerations. |
