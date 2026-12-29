# Research & Architecture Decisions: Jooya (جویا) Personal Job Agent MVP

**Feature**: `001-jooya-mvp`
**Date**: 2026-10-14
**Status**: Completed

---

## 1. Fact-Locked Résumé & Cover Letter Tailoring Engine

### Context & Problem
Traditional generative AI tools hallucinate skills, metrics, and past positions when tailoring résumés to match job postings. In job hunting, fabrication damages candidate reputation, fails employer vetting, and violates Principle II of the Jooya Constitution.

### Decision
Implement a two-stage **Constrained Extraction & Verification Pipeline** with mathematical fact locking:
1. **Fact Canonicalization**: When a user registers or uploads their résumé, it is parsed into atomic, immutable `UserFact` records (e.g., `role`, `skill`, `education`, `metric`, `project`).
2. **Deterministic Extraction & Schema Mapping**: For any target posting, required competencies are matched strictly against the candidate's active `UserFact` pool.
3. **Structured Generative Synthesis with Fact Pinning**: The LLM prompt is injected with the target posting text and *only* verified `UserFact` IDs. The LLM must output structured JSON referencing the specific fact IDs used for each bullet point or sentence.
4. **Post-Synthesis Fact Validator**: A deterministic Python validator checks that 100% of claims in the tailored résumé and cover letter map directly to active `UserFact` items. If a claim lacks provenance, synthesis is rejected.
5. **Interactive Gap Resolution**: When a posting requires a mandatory skill that is missing from the user's repository, the system halts autonomous preparation and sends an interactive query to the user in chat (e.g., *"The posting requires Power BI experience. Have you worked with this tool?"*). If the user confirms with details, a new verified `UserFact` is created.

### Alternatives Considered
- *Unconstrained LLM generation with post-hoc critique*: Prone to subtle embellishments that slip past critique prompts.
- *Template-only string interpolation*: Completely hallucination-free but results in stiff, unnatural phrasing that underperforms with employers.

---

## 2. Multichannel Gateway & Per-User Turn Queue Architecture

### Context & Problem
Jooya communicates across multiple conversational channels: Telegram, Bale, Web chat, and eventually WhatsApp. Users often send rapid bursts of text messages or voice notes. Standard async webhook handlers lead to race conditions, out-of-order execution, and duplicate LLM invocations.

### Decision
Implement a centralized **Gateway & Serialized Turn Stream** architecture in `apps/chat` (`jooya-chat`):
1. **Webhook Ingestion & Idempotency**: Telegram and Bale webhooks receive messages, verify HMAC secret tokens, check deduplication by `update_id` in Valkey, and respond with HTTP 200 within 1 second.
2. **Sliding-Window Turn Merging**: Inbound messages from a user are appended to a per-user Valkey Stream. A 4-second debounce timer merges contiguous messages into a single conversational turn.
3. **Single Active Run Enforcement**: Only one agent run per user executes at any given moment. Subsequent messages are queued until the active run yields.
4. **Persian Voice Processing (ASR)**: Inbound voice notes (up to 3 minutes) are routed directly to the audio transcription gateway (`POST /audio/transcriptions` with Whisper Persian fine-tuned weights). Audio files are stored ephemerally in encrypted scratch storage and permanently deleted within 24 hours.
5. **Immediate "Checking..." Acknowledgement**: If turn processing exceeds 3 seconds, a transient "Checking..." message is dispatched to keep the user informed.

### Alternatives Considered
- *Immediate per-message execution*: Causes fragmented reasoning when users break thoughts across 3-4 separate messages.
- *Client-side debounce only*: Unreliable across third-party messengers like Telegram and Bale where client behavior cannot be controlled.

---

## 3. Daily Job Hunt, Deduplication & Grounded Rationale Generation

### Context & Problem
Thousands of new jobs appear daily across Resana Core, Jaryan aggregation channels, and external feeds. Seekers need a focused digest of 3-7 high-quality opportunities without spam, duplicate proposals across channels, or recommendations from their current employer.

### Decision
Implement a multi-stage **Hunt & Grounded Evaluation Pipeline** in `apps/agent` (`jooya-agent`/`jooya-hunt`):
1. **Hard Candidate Pre-Filtering**:
   - Query candidate postings from Core `search` (+ Jaryan API).
   - Immediately filter against `BlockedEmployer` names, normalized aliases, and corporate email domains.
   - Filter against hard seeker constraints (salary floor, location/remote mode, employment type).
2. **Deduplication & Clustering**:
   - Compute a cluster key based on `hash(normalized_employer, normalized_title, city)` combined with Jaryan cluster IDs.
   - Discard any posting belonging to a cluster where the user has already applied or explicitly dismissed within 30 days.
3. **Compatibility Scoring & Grounded Explanation**:
   - Invoke Core `matching` (`POST /platform/v1/match/rank`) to compute taxonomy-based coverage and fit scores.
   - Select top 3 to 7 opportunities exceeding the seeker's minimum fit threshold.
   - Generate two concrete strength quotes extracted verbatim from the job description and one explicit gap notification (missing requirement).
4. **Zero-Result Transparency**: If no postings meet the threshold on a given day, send a clean message ("Nothing valuable found today") rather than lowering quality thresholds.

### Alternatives Considered
- *Vector-only semantic search*: High hallucination rate in matching specific technical prerequisites and poor performance on Iranian corporate naming variations.
- *Keyword-only SQL queries*: Missing semantic equivalents (e.g., "Full-Stack Dev" vs. "Senior Software Engineer").

---

## 4. Submission Engine, 2-Hour Veto Window & Deterministic Stop

### Context & Problem
Automated applications carry high risk if an agent acts impulsively. Furthermore, employers have distinct application procedures (Resana profile apply, direct email, or career portal forms). Users must retain absolute sovereignty and emergency control.

### Decision
Implement an **Isolated Submission Engine** in `apps/apply` (`jooya-apply`):
1. **Adapter Pattern for Channels**:
   - `resana_apply`: Submits via Core Applications API (`POST /platform/v1/applications`) with profile snapshot and tailored PDF.
   - `email`: Connects to user's personal mailbox via OAuth (Google/IMAP), sending plain-text message with PDF attachment, zero tracking pixels, and proper MIME headers.
   - `web_form`: Dispatches to `apps/browser` (`jooya-browser`) for allowlisted domains.
   - `assisted`: Delivers tailored materials directly to the user in chat with a one-click forward/share button (mandatory for personal messenger recruiter contacts).
2. **Submission Queue & 2-Hour Veto Window**:
   - In `autonomous_within_limits` mode, submissions are inserted into `application_submission` with `status = 'queued'` and `veto_until = NOW() + INTERVAL '2 hours'`.
   - The user receives an instant notification with an immediate "Cancel Submission" button.
   - A background job (`veto_release`) runs every 60 seconds, re-evaluating daily caps, employer blocklists, and posting status before dispatching.
3. **Deterministic Lexical `/stop` Gate**:
   - A pre-LLM lexical filter intercepts `/stop`, the "Stop" button, and phrases like "بس کن".
   - Executing stop runs a single atomic SQL transaction:
     ```sql
     UPDATE jooya_apply.application_submission 
     SET status = 'cancelled', updated_at = NOW() 
     WHERE seeker_id = :seeker_id AND status = 'queued';
     UPDATE jooya_api.seeker 
     SET status = 'paused', updated_at = NOW() 
     WHERE id = :seeker_id;
     ```
   - Execution finishes in < 5 seconds and operates completely independently of LLM availability.

### Alternatives Considered
- *Immediate synchronous sending without veto*: Strips user control and increases employer complaints.
- *LLM-based stop intent classification*: Unreliable; LLMs can misclassify edge-case stop commands or fail when the AI gateway is degraded.

---

## 5. Resana Core Platform Integration & Authority Contracts

### Context & Problem
Jooya is a specialized microservice within the Resana ecosystem. It must leverage Core capabilities (identity, search, billing, consent, comms) without creating circular dependencies or tight runtime coupling.

### Decision
1. **Authentication & Grants**: User identities are authenticated via Resana OAuth 2.0 / OIDC. Permissions to access profiles or send emails are governed through explicit Grants verified against Core `consent` (`GET /platform/v1/grants/check`).
2. **Authority & Policy Gate**: Every outward submission must pass policy evaluation in Core `agents` (`POST /platform/v1/policies/check`). Critical actions (offer acceptance, contract signing) are constitutionally denied.
3. **Usage Metering**: Submissions are metered via Core `billing` (`POST /platform/v1/usage`) with `Idempotency-Key: application_<id>`, ensuring zero double-charging.
4. **Document Archival**: Tailored résumés are generated and archived in Core `files` with anti-virus scanning and short-lived signed URLs.

---

## 6. Frontend Architecture, Theming & Iran-First Accessibility

### Context & Problem
`jooya-web` serves as the primary administrative dashboard, approval surface, and Mini App frontend. It must support high-contrast readability, RTL-first layout, offline resilience, and the three official Resana themes.

### Decision
1. **Tech Stack**: Next.js 16 (App Router) + React 19 + TypeScript 7 + Tailwind CSS 4 + `@resana/ui`.
2. **Three-Theme Architecture**: Driven by `data-theme` attribute on `<html>`:
   - `day`: Light surface (`#F8FAFC`), crisp typography (`#0B1020`), Red-Copper accent (`#FF5C47`).
   - `night`: Dark navy surface (`#0B1020`), soft cards (`#182238`), text (`#F8FAFC`).
   - `dark-blue`: Cosmic gradient (`#060913` with `#151D3B`), glowing accents (`#38BDF8`), translucent glassmorphism.
3. **Self-Hosted Offline Typography**: Local `@font-face` definitions for `IRANYekan` (Persian RTL) and `Cube` (English LTR) residing in `/public/fonts`. Zero dependencies on Google Fonts or blocked CDNs.
4. **Anti-FOUC Pre-Hydration Script**: Inline script in root layout reads `resana-theme` from `localStorage` and sets `data-theme` prior to paint.
5. **Mini App Validation**: Telegram and Bale Mini Apps use HMAC-SHA256 signature verification over `initData` with a strict 15-minute validity window.
