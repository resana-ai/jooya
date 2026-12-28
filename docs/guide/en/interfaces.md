# Jooya · Interfaces

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md) · [فارسی](../fa/interfaces.md)

Choose a Jaryan opening and a Vitrin résumé. Jooya keeps the application history. The signed-in person checks the final version and any destination-specific instructions.

<p align="center"><img src="../figures/connections.svg" alt="Service handoff and event delivery" width="496"></p>

Use the service base URL and audience-bound token for the target environment. Substitute identifiers from an authorized record. Inspect parameters, request fields and response types in the interactive reference before sending a request.

[Interactive reference](../../../apps/web/public/reference/index.html) · [Connections](../../explore.html?lang=en#connections) · [Filter tools](../../explore.html?lang=en#tools)

## Declared scopes

A dash means the public entry does not assert that flag. Verify effective permissions for the current session.

| Scope | Purpose | Assistant | Staff only |
| --- | --- | --- | --- |
| `jooya.opportunities:read` | See matched openings | Yes | — |
| `jooya.opportunities:write` | Search, save and dismiss openings | Yes | — |
| `jooya.applications:read` | See prepared and sent applications | Yes | — |
| `jooya.applications:write` | Prepare applications | Yes | — |
| `jooya.approvals:read` | See what waits for your approval | Yes | — |
| `jooya.approvals:write` | Approve or reject an application | — | — |
| `jooya.chat:write` | Talk to Jooya | Yes | — |
| `jooya.control:write` | Pause and resume Jooya | Yes | — |
| `jooya.autonomy:write` | Change how much Jooya may do alone | — | — |
| `jooya.settings:read` | See your search criteria | Yes | — |
| `jooya.settings:write` | Change your criteria and blocked employers | Yes | — |

## MCP tools

<p align="center"><img src="../figures/tools.svg" alt="Workflow, tools and verification" width="496"></p>

Each row names a tool and its declared class. Read the tool policy and approval steps before a change.

| Tool | Class | Activation indicated in the reference |
| --- | --- | --- |
| `jooya.add_fact` | `read` | No |
| `jooya.approve_or_reject_application` | `read` | No |
| `jooya.change_permission` | `read` | No |
| `jooya.compare_job_offer` | `read` | No |
| `jooya.delete_fact` | `read` | No |
| `jooya.delete_my_data` | `read` | No |
| `jooya.delete_my_resume` | `read` | No |
| `jooya.export_my_data` | `read` | No |
| `jooya.get_application` | `read` | No |
| `jooya.get_company_facts` | `read` | No |
| `jooya.get_job_search` | `read` | No |
| `jooya.get_jooya_status` | `read` | No |
| `jooya.get_my_limits` | `read` | No |
| `jooya.get_my_profile` | `read` | No |
| `jooya.get_my_resume` | `read` | No |
| `jooya.get_opportunity` | `read` | No |
| `jooya.get_waiting_approval` | `read` | No |
| `jooya.list_activity` | `read` | No |
| `jooya.list_blocked_employers` | `read` | No |
| `jooya.list_facts` | `read` | No |
| `jooya.list_job_searches` | `read` | No |
| `jooya.list_jooya_applications` | `read` | No |
| `jooya.list_jooya_opportunities` | `read` | No |
| `jooya.list_next_steps` | `read` | No |
| `jooya.list_overnight_openings` | `read` | No |
| `jooya.list_rules` | `read` | No |
| `jooya.list_saved_searches` | `read` | No |
| `jooya.list_waiting_approvals` | `read` | No |
| `jooya.list_weekly_reports` | `read` | No |
| `jooya.mark_application_sent` | `read` | No |
| `jooya.resume_jooya` | `read` | No |
| `jooya.search_records` | `read` | No |
| `jooya.try_rule` | `read` | No |
| `jooya.try_saved_search` | `read` | No |
| `jooya.unblock_employer` | `read` | No |
| `jooya.add_employer_questions` | `write` | No |
| `jooya.ask_jooya` | `write` | No |
| `jooya.block_employer` | `write` | No |
| `jooya.cancel_application` | `write` | No |
| `jooya.change_letter` | `write` | No |
| `jooya.check_job_posting` | `write` | No |
| `jooya.create_rule` | `write` | No |
| `jooya.create_saved_search` | `write` | No |
| `jooya.delete_rule` | `write` | No |
| `jooya.delete_saved_search` | `write` | No |
| `jooya.dismiss_opportunity` | `write` | No |
| `jooya.explain_match` | `write` | No |
| `jooya.hide_next_step` | `write` | No |
| `jooya.pause_jooya` | `write` | No |
| `jooya.prepare_application` | `write` | No |
| `jooya.remove_employer_question` | `write` | No |
| `jooya.save_opportunity` | `write` | No |
| `jooya.search_jobs_now` | `write` | No |
| `jooya.set_up_jooya` | `write` | No |
| `jooya.stop_job_search` | `write` | No |
| `jooya.suggest_letter` | `write` | No |
| `jooya.undo_job_search` | `write` | No |
| `jooya.update_rule` | `write` | No |
| `jooya.update_saved_search` | `write` | No |
| `jooya.write_follow_up` | `write` | No |

## Events

| Direction | Published contract names |
| --- | --- |
| Publishes | `jooya.match.found`, `jooya.application.prepared`, `jooya.application.submitted`, `jooya.report.sent` |
| Consumes | `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked`, `core.entitlement.changed`, `core.approval.decided`, `core.application.status_changed`, `core.application.withdrawn`, `core.job.closed`, `jaryan.job.closed`, `jaryan.alert.matched`, `vitrin.resume.exported` |
| Webhooks | — |

Match the event identifier to the receiving record before replaying a delivery. Confirm the connection separately for this installation.

## HTTP operations

| Method | Path | Operation |
| --- | --- | --- |
| `GET` | `/livez` | Liveness |
| `GET` | `/readyz` | Readiness |
| `GET` | `/v1/activity` | List Activity |
| `GET` | `/v1/advice` | List Advice |
| `POST` | `/v1/advice/hide` | Hide Advice |
| `GET` | `/v1/approvals/pending` | List Pending Approvals |
| `POST` | `/v1/approvals/{card_id}/answers` | Answer Questions |
| `DELETE` | `/v1/approvals/{card_id}/answers/{answer_id}` | Remove Question |
| `POST` | `/v1/approvals/{card_id}/chat-decision` | Decide In Chat |
| `POST` | `/v1/approvals/{card_id}/decision` | Submit Approval Decision |
| `POST` | `/v1/approvals/{card_id}/draft` | Draft Letter |
| `PUT` | `/v1/approvals/{card_id}/letter` | Change Letter |
| `POST` | `/v1/approvals/{card_id}/questions` | Add Questions |
| `GET` | `/v1/approvals/{card_id}/summary` | Approval Summary |
| `POST` | `/v1/chat/confirm` | Confirm Onboarding |
| `POST` | `/v1/chat/turns` | Process Chat Turn |
| `POST` | `/v1/chat/voice` | Process Voice Turn |
| `POST` | `/v1/emergency/resume` | Resume Operations |
| `GET` | `/v1/emergency/status` | Get Emergency Status |
| `POST` | `/v1/emergency/stop` | Trigger Emergency Stop |
| `GET` | `/v1/health` | Api Health |
| `GET` | `/v1/imports/{handoff_id}` | See Import |
| `POST` | `/v1/imports/{handoff_id}/accept` | Accept Import |
| `DELETE` | `/v1/me` | Erase My Data |
| `GET` | `/v1/me` | Get Me |
| `GET` | `/v1/me/export` | Export My Data |
| `POST` | `/v1/miniapp/session` | Authenticate Miniapp Session |
| `GET` | `/v1/offer-handovers/{handover}` | Read Offer |
| `GET` | `/v1/opportunities` | List Opportunities |
| `POST` | `/v1/opportunities/evaluate-external` | Evaluate External Posting |
| `POST` | `/v1/opportunities/hunt` | Run Job Hunt |
| `GET` | `/v1/opportunities/hunts` | List Hunts |
| `GET` | `/v1/opportunities/hunts/{run_id}` | Get Hunt |
| `POST` | `/v1/opportunities/hunts/{run_id}/stop` | Stop Hunt |
| `POST` | `/v1/opportunities/hunts/{run_id}/undo` | Undo Hunt |
| `GET` | `/v1/opportunities/overnight` | Overnight |
| `POST` | `/v1/opportunities/several` | Decide Several |
| `POST` | `/v1/opportunities/several/{receipt_id}/undo` | Undo Several |
| `GET` | `/v1/opportunities/{opp_id}` | Get Opportunity |
| `POST` | `/v1/opportunities/{opp_id}/dismiss` | Triage Dismiss Opportunity |
| `POST` | `/v1/opportunities/{opp_id}/prepare` | Triage Prepare Opportunity |
| `POST` | `/v1/opportunities/{opp_id}/read` | Read With Model |
| `POST` | `/v1/opportunities/{opp_id}/save` | Triage Save Opportunity |
| `GET` | `/v1/opportunities/{opp_id}/surroundings` | Get Surroundings |
| `POST` | `/v1/packages/prepare` | Prepare Application Package |
| `GET` | `/v1/reports/weekly` | List Weekly Reports |
| `DELETE` | `/v1/resume` | Remove Resume |
| `GET` | `/v1/resume` | See Resume |
| `GET` | `/v1/resume/file` | Resume File |
| `GET` | `/v1/rules` | List Rules |
| `POST` | `/v1/rules` | Add Rule |
| `POST` | `/v1/rules/read` | Understand Rule |
| `POST` | `/v1/rules/trial` | Try Rule |
| `DELETE` | `/v1/rules/{rule_id}` | Remove Rule |
| `PUT` | `/v1/rules/{rule_id}` | Change Rule |
| `GET` | `/v1/searches` | List Searches |
| `POST` | `/v1/searches` | Add Search |
| `POST` | `/v1/searches/read` | Understand Search |
| `POST` | `/v1/searches/trial` | Try Search |
| `DELETE` | `/v1/searches/{search_id}` | Remove Search |
| `PUT` | `/v1/searches/{search_id}` | Change Search |
| `GET` | `/v1/seekers/me` | Get My Profile |
| `PUT` | `/v1/seekers/me/autonomy` | Update Autonomy |
| `GET` | `/v1/seekers/me/blocked-employers` | List Blocked Employers |
| `POST` | `/v1/seekers/me/blocked-employers` | Add Blocked Employer |
| `DELETE` | `/v1/seekers/me/blocked-employers/{employer_id}` | Remove Blocked Employer |
| `PUT` | `/v1/seekers/me/criteria` | Update Criteria |
| `GET` | `/v1/seekers/me/facts` | List Facts |
| `POST` | `/v1/seekers/me/facts` | Add Fact |
| `DELETE` | `/v1/seekers/me/facts/{fact_id}` | Remove Fact |
| `PUT` | `/v1/seekers/me/letters` | Update Letters |
| `POST` | `/v1/seekers/onboard` | Onboard Seeker |
| `GET` | `/v1/submissions` | List Submissions |
| `POST` | `/v1/submissions/{submission_id}/followup` | Propose Followup |
| `POST` | `/v1/submissions/{submission_id}/followup/mark-sent` | Mark Followup Sent |
| `POST` | `/v1/submissions/{submission_id}/mark-sent` | Mark Submission Sent |
| `POST` | `/v1/submissions/{submission_id}/offer-handover` | Compare Offer |
| `GET` | `/v1/submissions/{submission_id}/package` | Get Submission Package |
| `GET` | `/v1/submissions/{submission_id}/resume` | Submission Resume |
| `POST` | `/v1/submissions/{submission_id}/retry` | Retry Application |
| `POST` | `/v1/submissions/{submission_id}/veto-cancel` | Cancel Waiting Submission |

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md)
