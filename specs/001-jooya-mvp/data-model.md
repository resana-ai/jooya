# Data Model & Schema Specification: Jooya (جویا) Personal Job Agent MVP

**Feature**: `001-jooya-mvp`
**Date**: 2026-10-14
**Database Engine**: PostgreSQL 18 (CloudNativePG cluster `jooya-pg`)
**ORM & Migration**: SQLAlchemy 2.1 (asyncpg) + Alembic 1.20

---

## 1. Database Schema Organization

In accordance with the Jooya Constitution and Engineering Handbook, data is organized across three dedicated schemas within the `jooya` database:
- `jooya_api`: Seeker profiles, search criteria, blocked employers, answer banks, and action audit ledgers.
- `jooya_agent`: Discovered opportunities, daily hunt runs, daily digests, and match feedback memory.
- `jooya_apply`: Application packages, submission records, approval cards, fact records, and browser sessions.

---

## 2. Schema: `jooya_api`

### 2.1 `seekers` (کارجویان)
Represents the core job seeker account and configuration.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Unique seeker ID |
| `user_id` | `VARCHAR(64)` | UNIQUE, NOT NULL | Resana Core platform user ID |
| `status` | `VARCHAR(32)` | NOT NULL, DEFAULT 'onboarding' | `onboarding`, `active`, `paused`, `archived` |
| `autonomy_level` | `VARCHAR(32)` | NOT NULL, DEFAULT 'act_with_approval' | `observe`, `suggest`, `act_with_approval`, `autonomous_within_limits` |
| `daily_cap` | `INTEGER` | NOT NULL, DEFAULT 3 | Configured daily application limit (max 5 standard, 10 pro) |
| `digest_time` | `TIME` | NOT NULL, DEFAULT '08:30:00' | Local time in Asia/Tehran for daily hunt digest |
| `primary_channel` | `VARCHAR(32)` | NOT NULL, DEFAULT 'bale' | `telegram`, `bale`, `web`, `whatsapp` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Account creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Last profile modification timestamp |

### 2.2 `hunt_criteria` (معیارهای شکار)
Versioned search preferences and job criteria.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Criteria version ID |
| `seeker_id` | `UUID` | FK `seekers(id)` ON DELETE CASCADE | Reference to seeker |
| `version` | `INTEGER` | NOT NULL | Sequential criteria version number |
| `target_roles` | `TEXT[]` | NOT NULL | Target job titles (e.g. `['حسابدار ارشد', 'Management Accountant']`) |
| `min_salary` | `BIGINT` | NULLABLE | Minimum desired monthly salary |
| `salary_currency` | `VARCHAR(8)` | NOT NULL, DEFAULT 'IRR' | Currency: `IRR` (Rials/Toman), `USD`, `EUR` |
| `cities` | `TEXT[]` | NOT NULL, DEFAULT '{}' | Acceptable cities (e.g. `['تهران', 'کرج']`) |
| `remote_preference` | `VARCHAR(32)` | NOT NULL, DEFAULT 'any' | `remote_only`, `hybrid_ok`, `onsite_ok`, `any` |
| `min_match_score` | `INTEGER` | NOT NULL, DEFAULT 70 | Minimum match score to proposal (0-100) |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT true | Whether this is the active criteria set |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Creation timestamp |

### 2.3 `blocked_employers` (کارفرمایان ممنوع)
Mandatory blacklisted employers and corporate affiliates.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Blacklist record ID |
| `seeker_id` | `UUID` | FK `seekers(id)` ON DELETE CASCADE | Reference to seeker |
| `employer_name` | `VARCHAR(255)` | NOT NULL | Raw employer company name |
| `normalized_name` | `VARCHAR(255)` | NOT NULL, INDEX | Cleaned Persian/English name for fuzzy matching |
| `domains` | `TEXT[]` | NOT NULL, DEFAULT '{}' | Corporate email/web domains (e.g. `['digikala.com']`) |
| `core_company_id` | `VARCHAR(64)` | NULLABLE | Reference to Resana Core company entity if verified |
| `is_current_employer` | `BOOLEAN` | NOT NULL, DEFAULT false | Flag identifying user's current employer |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Blacklist entry timestamp |

### 2.4 `action_ledger` (دفتر اقدامات)
Immutable audit log of all agent and user operations.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Ledger entry ID |
| `seeker_id` | `UUID` | FK `seekers(id)` ON DELETE CASCADE | Reference to seeker |
| `actor` | `VARCHAR(32)` | NOT NULL | `agent`, `user`, `system` |
| `action_type` | `VARCHAR(64)` | NOT NULL | e.g., `prepare_package`, `approve_submission`, `dispatch_application`, `emergency_stop` |
| `target_id` | `VARCHAR(128)` | NULLABLE | Target opportunity ID or submission ID |
| `channel` | `VARCHAR(32)` | NULLABLE | `resana_apply`, `email`, `web_form`, `assisted` |
| `policy_receipt` | `JSONB` | NULLABLE | Core policy evaluation response token |
| `details` | `JSONB` | NOT NULL, DEFAULT '{}' | Structured context (scores, reasons, recipients) |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Action execution timestamp |

---

## 3. Schema: `jooya_agent`

### 3.1 `opportunities` (فرصت‌های شغلی)
Discovered postings evaluated for a specific seeker.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Opportunity ID |
| `seeker_id` | `UUID` | FK `jooya_api.seekers(id)` | Reference to seeker |
| `job_posting_id` | `VARCHAR(128)` | NOT NULL | Source job posting identifier (Core or Jaryan) |
| `cluster_key` | `VARCHAR(128)` | NOT NULL, INDEX | Hash for deduplicating identical postings |
| `title` | `VARCHAR(255)` | NOT NULL | Job title |
| `company_name` | `VARCHAR(255)` | NOT NULL | Employer name |
| `match_score` | `INTEGER` | NOT NULL | Compatibility score (0-100) |
| `strengths` | `TEXT[]` | NOT NULL, DEFAULT '{}' | Quotes from posting matching candidate strengths |
| `gaps` | `TEXT[]` | NOT NULL, DEFAULT '{}' | Missing qualifications flagged for user review |
| `status` | `VARCHAR(32)` | NOT NULL, DEFAULT 'discovered' | `discovered`, `proposed`, `prepared`, `dismissed`, `saved`, `applied` |
| `dismiss_reason` | `VARCHAR(64)` | NULLABLE | Reason if dismissed: `low_salary`, `location`, `seniority`, `company`, `agency`, `other` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Status modification timestamp |

### 3.2 `hunt_runs` (اجراهای شکار)
Execution history of daily and on-demand job hunts.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Hunt run execution ID |
| `seeker_id` | `UUID` | FK `jooya_api.seekers(id)` | Reference to seeker |
| `run_type` | `VARCHAR(32)` | NOT NULL | `scheduled`, `instant`, `manual` |
| `postings_evaluated` | `INTEGER` | NOT NULL, DEFAULT 0 | Raw count of postings evaluated |
| `blocked_filtered` | `INTEGER` | NOT NULL, DEFAULT 0 | Count of postings blocked by blacklist |
| `opportunities_found` | `INTEGER` | NOT NULL, DEFAULT 0 | Count of matching opportunities generated |
| `duration_ms` | `INTEGER` | NOT NULL | Total execution time in milliseconds |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Run start timestamp |

---

## 4. Schema: `jooya_apply`

### 4.1 `user_facts` (واقعیت‌های کاربر)
Atomic, verified candidate capabilities enforcing Fact Lock.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Fact ID |
| `seeker_id` | `UUID` | FK `jooya_api.seekers(id)` | Reference to seeker |
| `category` | `VARCHAR(32)` | NOT NULL | `skill`, `experience`, `education`, `metric`, `project` |
| `content` | `TEXT` | NOT NULL | Verified statement or competency text |
| `source` | `VARCHAR(32)` | NOT NULL | `base_resume`, `chat_confirmation`, `resana_profile` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Fact registration timestamp |

### 4.2 `application_packages` (بسته‌های اپلای)
Tailored application artifacts with strict fact provenance.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Package ID |
| `opportunity_id` | `UUID` | FK `jooya_agent.opportunities(id)` | Target opportunity |
| `resume_asset_id` | `VARCHAR(128)` | NOT NULL | Storage ID in Core `files` for tailored PDF |
| `cover_letter` | `TEXT` | NOT NULL | Short, tailored cover letter text |
| `screening_answers` | `JSONB` | NOT NULL, DEFAULT '{}' | Mapped answers to posting questions |
| `fact_lock_provenance`| `UUID[]` | NOT NULL | Array of `user_facts.id` validating claims |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Package compilation timestamp |

### 4.3 `application_submissions` (ارسال درخواست‌ها)
Stateful record of external submission attempts.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Submission attempt ID |
| `seeker_id` | `UUID` | FK `jooya_api.seekers(id)` | Reference to seeker |
| `package_id` | `UUID` | FK `application_packages(id)` | Application package used |
| `channel` | `VARCHAR(32)` | NOT NULL | `resana_apply`, `email`, `web_form`, `assisted` |
| `status` | `VARCHAR(32)` | NOT NULL, DEFAULT 'draft' | `draft`, `queued`, `veto_window`, `submitted`, `delivered`, `failed`, `cancelled` |
| `veto_until` | `TIMESTAMPTZ` | NULLABLE | End timestamp of 2-hour veto window |
| `recipient` | `VARCHAR(255)` | NOT NULL | Target email address or endpoint URL |
| `external_id` | `VARCHAR(128)` | NULLABLE | Confirmation receipt or Core application ID |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Submission record creation timestamp |
| `submitted_at` | `TIMESTAMPTZ` | NULLABLE | Actual transmission timestamp |

### 4.4 `approval_cards` (کارت‌های تأیید)
Interactive cards for human authorization.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` (v7) | Primary Key | Approval card ID |
| `submission_id` | `UUID` | FK `application_submissions(id)` | Reference to submission |
| `decision` | `VARCHAR(32)` | NOT NULL, DEFAULT 'pending' | `pending`, `approved`, `rejected`, `expired` |
| `edited_payload` | `TEXT` | NULLABLE | User-edited cover letter or email text |
| `decided_at` | `TIMESTAMPTZ` | NULLABLE | Decision timestamp |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT NOW() | Card dispatch timestamp |

---

## 5. State Transition Diagrams

### 5.1 Seeker Lifecycle
```mermaid
stateDiagram-v2
    [*] --> onboarding: Registration
    onboarding --> active: Summary Confirmed
    active --> paused: /stop or pause_jooya
    paused --> active: /resume (Interactive)
    active --> archived: DSR Purge (72h)
    paused --> archived: DSR Purge (72h)
```

### 5.2 Application Submission Lifecycle
```mermaid
stateDiagram-v2
    [*] --> draft: Package Prepared
    draft --> queued: User Approval (act_with_approval)
    draft --> veto_window: Autonomous Rule Match (autonomous)
    veto_window --> cancelled: User Cancel / /stop
    veto_window --> submitted: 2h Expired + Safety Recheck Pass
    queued --> submitted: Queue Dispatcher
    submitted --> delivered: Confirmation Ack
    submitted --> failed: Transport Error (Alert User)
    delivered --> [*]
    cancelled --> [*]
```
