# Feature Specification: Jooya (جویا) Personal Job Agent MVP

**Feature Branch**: `001-jooya-mvp`

**Created**: 2026-10-14

**Status**: Ready for Planning

**Input**: User description: "priority of docs/rules/engineering-handbook.md is more than resana-pack\docs\talent\jooya.md which i changed jooya.md to specs/spec.md"

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Conversational Onboarding, Confidentiality Blocklist & Autonomy Setting (Priority: P1)

As a busy or employed professional seeking better career opportunities,
I want to onboard with Jooya via text or voice messaging, securely register my job preferences, immediately blacklist sensitive employers (such as my current company and its affiliates), and explicitly define the agent's autonomy and daily submission boundaries,
So that Jooya can search and represent me without threatening my current employment or overstepping my personal authority.

**Why this priority**: Without verified onboarding, criteria definition, confidentiality safeguards, and explicit user autonomy boundaries, the agent cannot safely begin hunting or proposing jobs.

**Independent Test**: Can be tested independently by having a user complete conversational onboarding (via chat or voice), verify that the "What I understood about you" confirmation card reflects all criteria and blocked companies, choose autonomy level `act_with_approval` with a cap of 3 submissions per day, and confirm that the seeker profile transitions from `onboarding` to `active`.

**Acceptance Scenarios**:

1. **Given** a new job seeker starting a conversation with Jooya on Telegram, Bale, or Web chat, **When** they send a text or voice message describing their target role, desired salary floor, preferred location/remote mode, and current employer, **Then** the system transcribes voice accurately, prompts for missing essential fields (maximum 8 questions total), records current and affiliated employers in a mandatory blocked employer list, and presents a summary confirmation card.
2. **Given** a seeker reviewing their onboarding summary card, **When** they confirm the facts and select an autonomy level, **Then** the system defaults to `act_with_approval`, enforces the seeker's daily application cap (default 3, maximum 5 for standard tier), and marks the profile as ready for daily hunting.
3. **Given** a seeker who uploads a base résumé document (PDF/DOCX) or imports their Resana profile, **When** the document is parsed, **Then** all verified skills, education, and past work experiences are cataloged into the seeker's personal fact repository, and any unparseable sections trigger a friendly clarification request rather than an unhandled error.

---

### User Story 2 - Daily Job Hunt, Match Rationale & Opportunity Triage (Priority: P1)

As an active job seeker with limited free time,
I want Jooya to evaluate hundreds of daily postings against my criteria, filter out duplicate postings and blacklisted employers, deliver a curated batch of 3 to 7 high-fit opportunities with explicit explanations of why each fits and what I lack, and allow me to triage each item with a single tap,
So that I can quickly decide which opportunities to pursue without manually searching multiple job portals.

**Why this priority**: Daily job discovery and honest match analysis represent the primary daily value loop of Jooya.

**Independent Test**: Can be tested by running the scheduled hunt for a test profile, verifying that zero postings from blocked employers or below the minimum match score reach the user, confirming that each delivered card includes quotes from the posting explaining strengths and gaps, and validating that user actions ("prepare", "dismiss with reason", "save") update opportunity states immediately.

**Acceptance Scenarios**:

1. **Given** an active seeker with configured criteria scheduled for 08:30 daily delivery, **When** the hunt executes across available job pools, **Then** it filters out all postings matching blocked employer names or domains, deduplicates multi-source postings, computes match scores, and delivers 3 to 7 top-ranked opportunities to the seeker's active messaging channel and web dashboard.
2. **Given** a delivered opportunity card, **When** the seeker views the details, **Then** the card displays an honest match explanation including at least two specific strength quotes from the job description and explicitly flags any required skill not present in the seeker's résumé.
3. **Given** an opportunity the seeker dislikes, **When** the seeker selects "Dismiss" and specifies a reason (e.g., "Salary too low" or "Seniority mismatch"), **Then** the opportunity is removed from the active list, the preference is recorded in agent memory, and if the same reason occurs 3 times across different postings, the system suggests a criteria adjustment rule.
4. **Given** a day where zero postings satisfy the seeker's minimum match criteria and filters, **When** the hunt completes, **Then** the system notifies the seeker that "Nothing valuable was found today" instead of padding the digest with low-quality or irrelevant postings.

---

### User Story 3 - Fact-Locked Application Package Preparation & Approval-First Submission (Priority: P1)

As an applicant who values accuracy and professional credibility,
I want Jooya to prepare a tailored résumé, concise cover letter, and screening answers derived strictly from my verified profile facts whenever I select "Prepare", present an approval card with full editability, and submit it through the proper employer channel only after I tap "Approve",
So that my applications are tailored and competitive without containing fabricated qualifications or being sent without my knowledge.

**Why this priority**: Applying to jobs is the core action of the product; strict fact-locking prevents hallucinations, while approval-first guarantees applicant agency and legal accuracy.

**Independent Test**: Can be tested by selecting "Prepare" on a matched opportunity, verifying that the generated résumé and letter contain zero unsupported assertions, confirming that missing requirements trigger an interactive user prompt rather than a hallucination, editing a line on the approval card, tapping "Approve", and verifying transmission via the designated channel (`resana_apply`, user email, or assisted apply).

**Acceptance Scenarios**:

1. **Given** a seeker tapping "Prepare" on a valid opportunity, **When** the agent generates the tailored package, **Then** every stated skill and achievement strictly references verified user facts; if the posting requires a qualification absent from the seeker's repository, the agent asks the seeker in chat (e.g., "Have you worked with Power BI?") before finalizing the package.
2. **Given** a generated application package ready for review, **When** the approval card appears in chat and on the web dashboard, **Then** the seeker can inspect the recipient, review the attached PDF and cover text, edit any sentence directly, and tap "Approve" or "Reject".
3. **Given** an approved package designated for email submission, **When** submission executes, **Then** it sends from the seeker's authenticated personal mailbox via OAuth, includes the tailored PDF attachment without tracking pixels, logs a permanent receipt in the seeker's action ledger, and increments the seeker's daily submission counter.
4. **Given** a seeker who has reached their daily submission cap (e.g., 3 of 3), **When** they attempt to approve an additional package, **Then** the system notifies them that the daily limit is reached and offers to schedule the submission for the next business morning.

---

### User Story 4 - Deterministic Stop & Emergency Queue Purge (Priority: P1)

As a user who needs immediate control over automated activities,
I want to send `/stop` in chat or click an emergency stop button at any time,
So that all active agent runs, scheduled hunts, and pending submissions are aborted immediately and unconditionally.

**Why this priority**: User safety and trust require an instant, infallible brake that does not depend on probabilistic LLM understanding.

**Independent Test**: Can be tested by queueing multiple pending submissions, sending `/stop` or "بس کن" in chat, and verifying that all queued submissions are cancelled within 5 seconds and no further outward actions execute.

**Acceptance Scenarios**:

1. **Given** queued submissions or active agent executions, **When** the seeker types `/stop`, clicks "Stop", or types recognized stop phrases ("بس کن", "stop"), **Then** a deterministic rule intercepts the command prior to LLM processing, cancels all queued submissions in the database within 5 seconds, and notifies the seeker that operations are paused.
2. **Given** a paused seeker profile, **When** any background hunt or external event triggers, **Then** all outbound actions are withheld, and incoming approval decisions return an explicit paused state until the seeker interactively executes `/resume`.

---

### User Story 5 - Autonomous Submissions within User Rules with Veto Window (Priority: P2)

As an experienced seeker comfortable with automated applying,
I want to optionally enable "Autonomous within limits" mode with strict filter rules (e.g., match score ≥ 85%, salary ≥ 50M Toman, max 2 per day) protected by a mandatory 2-hour veto window,
So that high-confidence applications are dispatched automatically while still giving me time to review and cancel if desired.

**Why this priority**: Enhances power-user productivity while upholding the constitutional mandate for non-negotiable safety guardrails.

**Independent Test**: Can be tested by configuring autonomous mode with a 2-hour veto window, generating a package that satisfies all rules, verifying that a notification arrives with a countdown timer, cancelling one package within the window, and allowing another package to pass the countdown and verify submission after re-checking all rules.

**Acceptance Scenarios**:

1. **Given** a seeker who has upgraded to autonomous mode and configured strict threshold rules, **When** an opportunity scores above the threshold and satisfies all criteria, **Then** the agent compiles the package and places it into the submission queue with a minimum 2-hour veto window, immediately notifying the seeker with a direct "Cancel submission" button.
2. **Given** a package in the veto queue, **When** the seeker taps "Cancel" before the veto window expires, **Then** the submission is permanently cancelled and moved to the dismissed archive with zero outward transmission.
3. **Given** a package whose veto window expires without cancellation, **When** the release processor executes, **Then** it re-validates all rules (daily cap, blocklist, active posting status, global kill switch) and dispatches the submission only if all checks remain green.

---

### User Story 6 - Forwarded Posting & External Link Evaluation (Priority: P2)

As a job seeker who discovers job postings in Telegram channels or across the web,
I want to forward any channel post or paste a job link directly into Jooya chat,
So that Jooya can analyze it against my profile, provide the same honest match analysis, and prepare an application package if I choose.

**Why this priority**: A large volume of Iranian job postings circulate through Telegram channels and informal postings rather than centralized job portals.

**Independent Test**: Can be tested by forwarding a Telegram job posting to the bot, verifying that Jooya extracts the role, requirements, and contact channel within 15 seconds, displays a match score and gap analysis, and properly categorizes the submission path.

**Acceptance Scenarios**:

1. **Given** a seeker forwarding a message from a public Telegram channel to the Jooya bot, **When** the message is received, **Then** Jooya parses the role title, requirements, and employer contact within 15 seconds and delivers an opportunity card with a match explanation.
2. **Given** a forwarded posting that lists an individual's personal Telegram ID or phone number as the contact, **When** the seeker requests to apply, **Then** the system compiles the tailored files and text and delivers an "Assisted Apply" card so the seeker can forward the materials themselves, strictly refusing to send automated messages to personal messenger accounts.

---

### User Story 7 - Application Tracking, Polite Follow-Up & Weekly Performance Digest (Priority: P2)

As an active job applicant,
I want Jooya to track the status of all submitted applications, propose a polite follow-up if an employer has not replied after 7 days, and deliver a comprehensive weekly progress digest every Friday,
So that I maintain an organized job hunt and know exactly what is working without maintaining spreadsheets.

**Why this priority**: Post-application follow-up and reflective analytics keep job searches structured, encouraging continuous optimization.

**Independent Test**: Can be tested by simulating an application with 7 days of inactivity, verifying that a polite follow-up draft appears in the approval inbox (limited to exactly one follow-up per application), and validating that the Friday weekly digest accurately summarizes applications sent, employer replies, interviews scheduled, and pattern insights.

**Acceptance Scenarios**:

1. **Given** an application submitted via email or platform apply that has received no reply after 7 calendar days, **When** the follow-up scheduler runs, **Then** it drafts a single polite follow-up message in the approval inbox for seeker approval; no automated follow-up is ever transmitted without seeker consent.
2. **Given** an application where the employer updates the status to "Interview Scheduled", **When** the event is received, **Then** the seeker receives an immediate high-priority alert in their primary messaging channel and dashboard.
3. **Given** an active seeker on Friday morning, **When** the weekly digest is compiled, **Then** it delivers a structured summary: total postings reviewed, suitable opportunities found, applications submitted, replies received, and actionable pattern insights (e.g., "Remote roles yielded a 2x higher reply rate than on-site postings").

---

### User Story 8 - Web Dashboard & Messenger Mini App Management (Priority: P3)

As a job seeker accessing Jooya from desktop or mobile devices,
I want a responsive, bilingual (Persian RTL and English LTR) web dashboard and messenger Mini App featuring three visual themes (`day`, `night`, `dark-blue`),
So that I can review my approval inbox, inspect the action ledger, edit my criteria, and manage my privacy settings comfortably in any environment.

**Why this priority**: Provides comprehensive visual oversight and management capabilities beyond chat turn constraints.

**Independent Test**: Can be tested by accessing `jooya-web` and Telegram/Bale Mini Apps, verifying that theme and language switchers toggle styles and layout direction seamlessly, verifying sticky glassmorphic navigation and 4-column footer, and confirming that all approval cards and ledger entries can be viewed and interacted with.

**Acceptance Scenarios**:

1. **Given** a user opening the web dashboard or Mini App, **When** they toggle between Persian (`fa`) and English (`en`), **Then** the layout switches between RTL (`dir="rtl"`) and LTR (`dir="ltr"`), using local `IRANYekan` font for Persian and `Cube` for English without external font CDN dependencies.
2. **Given** a user viewing the dashboard, **When** they toggle between `day`, `night`, and `dark-blue` themes, **Then** the UI updates all surface variables, card elevations, and gradients instantly without flash of unstyled content (FOUC).
3. **Given** a user reviewing the Action Ledger tab, **When** they inspect past submissions, **Then** every action displays its timestamp, target company, submission channel, package snapshot link, and seeker approval status.

---

### User Story 9 - Headless Browser Form Filling for Allowlisted Domains (Priority: P3)

As a seeker applying to companies that require web application forms,
I want Jooya to fill form fields on pre-approved, allowlisted job portals using only my verified facts, capture a preview screenshot for my approval, and submit only after my explicit confirmation,
So that I can apply to external portals without tedious repetitive typing while retaining absolute visual control.

**Why this priority**: Automates complex external ATS forms while protecting seeker credentials and preventing unauthorized form submissions.

**Independent Test**: Can be tested on an allowlisted mock ATS form by triggering browser preparation, verifying that fields are mapped accurately, checking that a full-page preview screenshot is rendered for approval, confirming that missing or sensitive questions halt the process to ask the user, and verifying receipt screenshot capture after user approval.

**Acceptance Scenarios**:

1. **Given** an opportunity hosted on an allowlisted employer career site, **When** the seeker taps "Prepare", **Then** the sandboxed runner opens the form, populates fields strictly from verified candidate facts, captures a pre-submission screenshot, and delivers an approval card with the screenshot.
2. **Given** a form containing an unknown required field or sensitive question (e.g., military service, marital status, or salary negotiation), **When** the form mapper encounters the field, **Then** it halts automation and presents the question directly to the seeker in chat rather than guessing.
3. **Given** an external form presenting a CAPTCHA or requiring a third-party login, **When** detected, **Then** the agent immediately converts the application to "Assisted Apply", provides the prepared materials and link to the user, and never attempts CAPTCHA bypassing.

---

### User Story 10 - MCP Tool Server Integration (Priority: P3)

As an authorized user interacting through external AI assistants or IDE extensions,
I want Jooya to expose safe Model Context Protocol (MCP) tools for listing my opportunities, reading application statistics, and triggering an emergency pause,
So that I can monitor my job search from auxiliary workflows while strictly preventing automated resume triggers from third-party tools.

**Why this priority**: Enables composable multi-agent workflows while reinforcing constitutional safety boundaries.

**Independent Test**: Can be tested by invoking the MCP tools via an authenticated MCP client, verifying that `list_jooya_opportunities` returns active opportunities, `pause_jooya` immediately halts outward actions, and attempting to execute unauthorized resume or submission actions via MCP is blocked with appropriate permissions errors.

**Acceptance Scenarios**:

1. **Given** an authenticated MCP client, **When** `list_jooya_opportunities` is called with status filters, **Then** it returns the seeker's current opportunity list with match summaries and scores.
2. **Given** an authorized client pulling the emergency brake via `pause_jooya`, **When** executed, **Then** all pending submissions are cancelled and the agent enters a paused state identical to `/stop`.
3. **Given** any MCP tool request attempting to execute `/resume` or submit an application autonomously, **When** received, **Then** the system rejects the request, mandating that resuming and submitting require direct interactive human authentication.

---

## Edge Cases

- **Current Employer Renaming or M&A**: If a blacklisted employer changes names or operates under a newly acquired subsidiary, how does Jooya protect the user?
  - *Resolution*: During intake, Jooya resolves corporate hierarchies using the company directory, links shared email domains, and prompts the user to confirm recognized affiliates. If ambiguity exists, the system flags the company for user review before proposing.
- **Flawed or Inaudible Voice Message**: What happens when a user sends a noisy, partial, or unintelligible voice note?
  - *Resolution*: If speech-to-text confidence falls below 75%, Jooya presents its best transcription interpretation and asks the user to confirm or re-record, rather than taking unintended action.
- **Sudden AI Gateway / LLM Outage**: What happens if the generative AI service is unreachable during a scheduled hunt?
  - *Resolution*: The system degrades gracefully to deterministic matching mode. Postings are filtered and ranked based on structured taxonomy overlap; digests are delivered with standard match percentages, while detailed synthesized narrative prose is omitted with a transparent system notification.
- **Email Connection Revoked or Expired**: What happens if a seeker's Google OAuth token expires while an email submission is pending in the veto queue?
  - *Resolution*: The veto release job detects token invalidation, converts the submission into an "Assisted Apply" package, and notifies the seeker in chat with ready-to-send files and a re-authentication prompt.
- **Duplicate Job Postings Across Multiple Portals**: How does Jooya prevent applying twice to the same job advertised on both Resana and external boards?
  - *Resolution*: Opportunities are clustered using deduplication keys (Jaryan cluster ID or normalized employer + title hash + high semantic similarity). Once an application is prepared or submitted for any posting in a cluster, all other postings in that cluster are marked as `already_applied`.
- **Sensitive Form Inquiries**: How does the system handle external application forms asking for sensitive personal demographic attributes (age, marital status, religion, military exemption)?
  - *Resolution*: Sensitive questions are never answered automatically or stored for automated reuse. They are presented individually to the user on each occurrence and excluded from ranking algorithms.
- **High-Velocity Messaging (Message Flooding)**: What happens if an excited seeker sends 5 rapid messages within 3 seconds?
  - *Resolution*: Inbound messages from the same user within a 4-second sliding window are aggregated into a single conversational turn before invoking the agent reasoning pipeline.
- **Operator Emergency Kill Switch**: What happens if a system anomaly or widespread bug is identified?
  - *Resolution*: Platform operators can trigger a global kill switch requiring two-person authentication that halts all outward submissions across all users within 60 seconds.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST support multi-channel conversational interaction via Telegram bot, Bale bot, and web chat.
- **FR-002**: System MUST transcribe Persian and English voice messages up to 3 minutes, achieving transcription p95 latency under 6 seconds, and purge raw audio files within 24 hours.
- **FR-003**: System MUST collect user career criteria across target roles, salary floor, location/remote preferences, language, and employment types during onboarding within a maximum of 8 questions.
- **FR-004**: System MUST enforce a mandatory Blocked Employer list from day one of onboarding, supporting company names, affiliated corporate subsidiaries, and corporate email domains.
- **FR-005**: System MUST permanently exclude any job posting associated with a blocked employer from retrieval, evaluation, proposal, and application.
- **FR-006**: System MUST parse base résumés in PDF and DOCX formats (up to 10 MB) and populate a structured candidate fact repository.
- **FR-007**: System MUST support importing canonical candidate profiles from Resana Core via verified user Grants.
- **FR-008**: System MUST support four distinct autonomy levels: `observe`, `suggest`, `act_with_approval`, and `autonomous_within_limits`.
- **FR-009**: System MUST set `act_with_approval` as the default autonomy level for all new users.
- **FR-010**: System MUST strictly prohibit any `critical` action, including accepting or declining job offers, signing legal documents, committing to salary terms, transferring money, or transmitting government identity or banking credentials.
- **FR-011**: System MUST execute scheduled daily job hunts (default 08:30 Asia/Tehran, Saturday through Wednesday) and deliver between 3 and 7 top-ranked opportunities satisfying the user's criteria.
- **FR-012**: System MUST notify the seeker when zero qualified postings exist rather than padding the digest with weak or sub-threshold postings.
- **FR-013**: System MUST display an honest match explanation for every proposed opportunity, quoting specific strengths from the job posting and clearly highlighting missing qualifications.
- **FR-014**: System MUST allow users to triage opportunities with single-click actions: "Prepare", "Save", and "Dismiss with reason".
- **FR-015**: System MUST suggest an automated filter rule whenever a user cites the same dismissal reason 3 times.
- **FR-016**: System MUST generate tailored application packages (customized résumé, targeted cover letter, and screening question answers) derived strictly from verified candidate facts.
- **FR-017**: System MUST enforce a strict Fact Lock: zero generation, synthesis, or exaggeration of candidate experience, skills, or metrics not present in the user's verified repository.
- **FR-018**: System MUST actively prompt the user in chat whenever a target posting requires a qualification absent from the candidate's profile, rather than fabricating a response.
- **FR-019**: System MUST present an approval card in chat and on the web dashboard containing an editable payload (text and attachment preview) before any outward submission in `act_with_approval` mode.
- **FR-020**: System MUST support three standard submission adapters: Resana profile apply (`resana_apply`), authenticated personal email (`email`), and assisted apply packages (`assisted`).
- **FR-021**: System MUST send email applications strictly through the user's connected mailbox via OAuth without embedded tracking pixels.
- **FR-022**: System MUST enforce user-configured daily submission caps (default 3, hard ceiling 5 for standard tier, 10 for pro tier).
- **FR-023**: System MUST prevent duplicate applications to the same employer or posting cluster within a rolling 30-day window.
- **FR-024**: System MUST provide a deterministic `/stop` command, UI button, and Persian phrase detector ("بس کن") that cancels all active runs and purges queued submissions within 5 seconds without relying on LLM interpretation.
- **FR-025**: System MUST enforce a minimum 2-hour veto window (`veto_until`) for all submissions generated under `autonomous_within_limits` mode, providing real-time user notification and instant cancellation controls.
- **FR-026**: System MUST re-verify all safety rules (daily cap, blocklist, active posting status, kill switch) at the exact moment of veto release before external transmission.
- **FR-027**: System MUST evaluate forwarded Telegram channel posts and external job URLs, delivering match scores and gap analyses within 15 seconds.
- **FR-028**: System MUST convert any application requiring contact with an individual recruiter's personal messaging account into an "Assisted Apply" package, strictly refusing automated messaging to personal accounts.
- **FR-029**: System MUST propose at most one polite follow-up draft for unanswered applications after 7 days, requiring explicit user approval before sending.
- **FR-030**: System MUST deliver a structured weekly analytics digest every Friday summarizing funnel statistics and pattern insights.
- **FR-031**: System MUST provide a responsive web dashboard (`jooya-web`) and Telegram/Bale Mini Apps with authenticated 15-minute sessions validated via `initData` HMAC signatures.
- **FR-032**: System MUST implement exactly three first-class themes (`day`, `night`, `dark-blue`) using `data-theme` on the root HTML tag.
- **FR-033**: System MUST support full bilingual internationalization: Persian (`fa`) with RTL layout and English (`en`) with LTR layout, loaded from local dictionaries.
- **FR-034**: System MUST self-host all fonts (`IRANYekan` for Persian and `Cube` for English) and brand SVG assets locally in `/public/`, with zero reliance on external CDNs or Google Fonts.
- **FR-035**: System MUST maintain an immutable, user-visible Action Ledger recording every outward action, approval timestamp, recipient, and status.
- **FR-036**: System MUST allow users to view and delete any item from their agent memory, with deletions taking effect on the subsequent agent execution.
- **FR-037**: System MUST support full user Data Subject Rights (DSR) export and purge within 72 hours of request across all storage tiers.
- **FR-038**: System MUST execute sandboxed headless browser form filling exclusively on pre-vetted, allowlisted ATS domains with visual pre-submission screenshots requiring user approval.
- **FR-039**: System MUST immediately halt browser form automation upon detecting CAPTCHAs, third-party login walls, or sensitive questions, converting the task to "Assisted Apply".
- **FR-040**: System MUST expose safe Model Context Protocol (MCP) tools for reading opportunities and statistics, and a safety brake (`pause_jooya`), while prohibiting autonomous application submission via MCP.
- **FR-041**: System MUST record all database state mutations and outbound domain events in a transactional outbox table within the same transaction.
- **FR-042**: System MUST ensure event consumer idempotency by logging incoming CloudEvent IDs in a processed events registry with a minimum 7-day retention window.
- **FR-043**: System MUST return RFC 9457 compliant `application/problem+json` error responses for all failed API interactions.
- **FR-044**: System MUST aggregate inbound user messages arriving within a 4-second sliding window into a single conversational turn.
- **FR-045**: System MUST support a dual-operator global kill switch capable of halting all outward application actions across the platform within 60 seconds.

### Key Entities *(include if feature involves data)*

- **Seeker (کارجو)**: The core user profile entity representing the job hunter. Attributes include account identifiers, current employment status, base résumé references, active autonomy level, daily application caps, quiet hour preferences, and account state (`onboarding`, `active`, `paused`).
- **HuntCriteria (معیارهای شکار)**: Versioned specification of user search parameters. Attributes include target job titles, minimum salary floor, accepted currencies (Toman, USD, EUR), preferred cities, remote/hybrid allowances, minimum acceptable match score, and criteria version number.
- **BlockedEmployer (کارفرمای ممنوع)**: Blacklisted corporate entities. Attributes include employer name, normalized variations, associated corporate email domains, match strictness, and date added.
- **Opportunity (فرصت شغلی)**: A discovered job posting evaluated for a specific seeker. Attributes include job title, company name, source portal/channel, raw posting text, match score, strengths analysis, gaps analysis, posting cluster key, and current state (`discovered`, `proposed`, `prepared`, `dismissed`, `saved`, `applied`).
- **ApplicationPackage (بسته‌ی اپلای)**: The compiled application materials tailored for a specific opportunity. Attributes include tailored résumé document reference, customized cover letter text, answers to screening questions, fact-lock verification hash, creation timestamp, and package version.
- **ApplicationSubmission (ارسال درخواست)**: Record of an external application attempt. Attributes include target opportunity reference, package snapshot, submission channel (`resana_apply`, `email`, `web_form`, `assisted`), current status (`draft`, `queued`, `veto_window`, `submitted`, `delivered`, `failed`, `cancelled`), scheduled veto release timestamp, and external confirmation receipts.
- **ApprovalCard (کارت تأیید)**: Interactive authorization card presented to the user. Attributes include submission reference, recipient preview, attachment link, editable payload text, creation timestamp, decision state (`pending`, `approved`, `rejected`, `expired`), and decision timestamp.
- **ActionLedgerEntry (دفتر اقدامات)**: Immutable audit record of agent and user actions. Attributes include timestamp, actor (`user`, `agent`), action category, target entity, channel utilized, policy validation receipt, and outcome details.
- **AnswerBankItem (بانک پاسخ‌ها)**: Pre-verified candidate responses to recurring non-sensitive application questions. Attributes include question category (notice period, start date, relocation willingness), verified text response, and last confirmation date.
- **UserFact (واقعیت کاربر)**: Atomic verified candidate capability or credential extracted from verified résumés or user chat confirmations. Attributes include fact category (skill, education, role, project, certificate), description, verification source, and verification timestamp.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: New users can complete conversational onboarding, configure criteria, establish their employer blocklist, and activate their profile in under 4 minutes.
- **SC-002**: 100% of job postings originating from blocked employers or their verified email domains are successfully blocked from proposing or applying (zero false negatives).
- **SC-003**: 100% of tailored résumés and cover letters pass the Fact Lock check, with zero fabricated skills, experiences, or metrics across all generated packages.
- **SC-004**: Execution of `/stop` or clicking "Stop" guarantees complete cancellation of all pending submissions from the queue in under 5 seconds.
- **SC-005**: First text response in chat arrives within 3 seconds (p95), and 60-second voice message transcription finishes in under 6 seconds (p95).
- **SC-006**: Forwarded postings from Telegram or external URLs are evaluated and presented with match explanations in under 15 seconds (p95).
- **SC-007**: Scheduled daily opportunity digests are successfully delivered to 99% of active seekers within ±15 minutes of their configured delivery hour.
- **SC-008**: Zero duplicate applications are submitted to the same employer or posting cluster within any rolling 30-day window.
- **SC-009**: The web dashboard and Mini Apps achieve 100% accessibility compliance against WCAG 2.2 AA standards and complete visual rendering across all three themes without layout shift or FOUC.
- **SC-010**: All user data export and deletion requests (DSR) execute completely across all database tables, caches, and object stores within 72 hours.

---

## Assumptions

- **Target Audience**: Employed or busy Iranian professionals seeking domestic or remote employment who prioritize confidentiality, time savings, and application quality over bulk spam.
- **Primary Channels**: Messaging platforms (Telegram and Bale) serve as the high-frequency daily interaction touchpoints, while the web dashboard (`jooya-web`) serves as the administrative, tracking, and detailed review surface.
- **Platform Dependencies**: Jooya relies on Resana Core for canonical identity authentication, OAuth consent/grant verification, platform job search indexes, and billing quota metering, but maintains independent databases, services, and execution workers.
- **AI Processing Boundaries**: Generative AI models are strictly constrained to natural language parsing, translation, match synthesis, and template drafting under deterministic schema constraints; they never make autonomous policy or submission decisions.
- **Language & Cultural Context**: Primary user interactions occur in Persian (`fa`) with Jalali calendar conventions (Saturday–Wednesday work week), while English (`en`) is fully supported for international and remote job searches.
