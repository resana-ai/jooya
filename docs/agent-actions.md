# What an assistant can do in Jooya

Written by `python -m jooya_api.mcp.actions`; do not edit it by hand. A test fails when a route has
neither a tool nor a reason here.

The signed-in person can grant Resana Copilot three additional permissions. Other assistants cannot
request them. `jooya.applications:write` prepares an application or changes its draft. `jooya.settings:read`
shows the saved criteria and preferences. `jooya.settings:write` can change filters, rules and blocked
employers. To change these permissions, review or revoke the grant in your Resana account.

Every tool uses the person's own token and the same route as the page. No tool reaches an employer:
sending needs the person's yes on the approval's page, or with the button in their own verified chat.
Tools that only give a link change nothing, so the manifest declares them as `read`. Declared as
`critical`, Core would ask for an approval first, and it has none for people without an organisation.

| Tool | Effect | Route | Scope |
|---|---|---|---|
| `ask_jooya` | changes the person's own data | `POST /v1/chat/turns` | `jooya.chat:write` |
| `list_jooya_applications` | reads | `GET /v1/submissions` | `jooya.applications:read` |
| `list_jooya_opportunities` | reads | `GET /v1/opportunities` | `jooya.opportunities:read` |
| `search_records` | reads | `GET /v1/opportunities` | `jooya.opportunities:read` |
| `pause_jooya` | changes the person's own data | `POST /v1/emergency/stop` | `jooya.control:write` |
| `get_opportunity` | reads | `GET /v1/opportunities/{opp_id}` | `jooya.opportunities:read` |
| `get_company_facts` | reads | `GET /v1/opportunities/{opp_id}/surroundings` | `jooya.opportunities:read` |
| `search_jobs_now` | changes the person's own data | `POST /v1/opportunities/hunt` | `jooya.opportunities:write` |
| `check_job_posting` | changes the person's own data | `POST /v1/opportunities/evaluate-external` | `jooya.opportunities:write` |
| `explain_match` | changes the person's own data | `POST /v1/opportunities/{opp_id}/read` | `jooya.opportunities:write` |
| `save_opportunity` | changes the person's own data | `POST /v1/opportunities/{opp_id}/save`, `POST /v1/opportunities/several` | `jooya.opportunities:write` |
| `dismiss_opportunity` | changes the person's own data | `POST /v1/opportunities/{opp_id}/dismiss` | `jooya.opportunities:write` |
| `prepare_application` | changes the person's own data | `POST /v1/opportunities/{opp_id}/prepare`, `POST /v1/packages/prepare` | `jooya.applications:write` |
| `list_job_searches` | reads | `GET /v1/opportunities/hunts` | `jooya.opportunities:read` |
| `get_job_search` | reads | `GET /v1/opportunities/hunts/{run_id}` | `jooya.opportunities:read` |
| `list_overnight_openings` | reads | `GET /v1/opportunities/overnight` | `jooya.opportunities:read` |
| `stop_job_search` | changes the person's own data | `POST /v1/opportunities/hunts/{run_id}/stop` | `jooya.opportunities:write` |
| `undo_job_search` | changes the person's own data | `POST /v1/opportunities/hunts/{run_id}/undo` | `jooya.opportunities:write` |
| `list_waiting_approvals` | reads | `GET /v1/approvals/pending` | `jooya.approvals:read` |
| `get_waiting_approval` | reads | `GET /v1/approvals/{card_id}/summary` | `jooya.approvals:read` |
| `suggest_letter` | changes the person's own data | `POST /v1/approvals/{card_id}/draft` | `jooya.applications:write` |
| `change_letter` | changes the person's own data | `PUT /v1/approvals/{card_id}/letter` | `jooya.applications:write` |
| `add_employer_questions` | changes the person's own data | `POST /v1/approvals/{card_id}/answers` | `jooya.applications:write` |
| `remove_employer_question` | changes the person's own data | `DELETE /v1/approvals/{card_id}/answers/{answer_id}` | `jooya.applications:write` |
| `approve_or_reject_application` | gives a link; the person presses the button | `POST /v1/approvals/{card_id}/decision` | `jooya.approvals:read` |
| `get_application` | reads | `GET /v1/submissions/{submission_id}/package` | `jooya.applications:read` |
| `cancel_application` | changes the person's own data | `POST /v1/submissions/{submission_id}/veto-cancel` | `jooya.control:write` |
| `write_follow_up` | changes the person's own data | `POST /v1/submissions/{submission_id}/followup` | `jooya.applications:write` |
| `mark_application_sent` | gives a link; the person presses the button | `POST /v1/submissions/{submission_id}/mark-sent`, `POST /v1/submissions/{submission_id}/followup/mark-sent` | `jooya.applications:read` |
| `compare_job_offer` | gives a link; the person presses the button | `POST /v1/submissions/{submission_id}/offer-handover` | `jooya.applications:read` |
| `list_saved_searches` | reads | `GET /v1/searches` | `jooya.settings:read` |
| `create_saved_search` | changes the person's own data | `POST /v1/searches` | `jooya.settings:write` |
| `update_saved_search` | changes the person's own data | `PUT /v1/searches/{search_id}`, `PUT /v1/seekers/me/criteria` | `jooya.settings:write` |
| `delete_saved_search` | changes the person's own data | `DELETE /v1/searches/{search_id}` | `jooya.settings:write` |
| `try_saved_search` | reads | `POST /v1/searches/trial` | `jooya.settings:write` |
| `list_rules` | reads | `GET /v1/rules` | `jooya.settings:read` |
| `create_rule` | changes the person's own data | `POST /v1/rules` | `jooya.settings:write` |
| `update_rule` | changes the person's own data | `PUT /v1/rules/{rule_id}` | `jooya.settings:write` |
| `delete_rule` | changes the person's own data | `DELETE /v1/rules/{rule_id}` | `jooya.settings:write` |
| `try_rule` | reads | `POST /v1/rules/trial` | `jooya.settings:write` |
| `get_my_profile` | reads | `GET /v1/seekers/me` | `jooya.settings:read` |
| `get_my_limits` | reads | `GET /v1/me` | `jooya.settings:read` |
| `set_up_jooya` | changes the person's own data | `POST /v1/seekers/onboard` | `jooya.settings:write` |
| `list_facts` | reads | `GET /v1/seekers/me/facts` | `jooya.settings:read` |
| `add_fact` | gives a link; the person presses the button | `POST /v1/seekers/me/facts` | `jooya.settings:read` |
| `delete_fact` | gives a link; the person presses the button | `DELETE /v1/seekers/me/facts/{fact_id}` | `jooya.settings:read` |
| `list_blocked_employers` | reads | `GET /v1/seekers/me/blocked-employers` | `jooya.settings:read` |
| `block_employer` | changes the person's own data | `POST /v1/seekers/me/blocked-employers` | `jooya.settings:write` |
| `unblock_employer` | gives a link; the person presses the button | `DELETE /v1/seekers/me/blocked-employers/{employer_id}` | `jooya.settings:read` |
| `change_permission` | gives a link; the person presses the button | `PUT /v1/seekers/me/autonomy` | `jooya.settings:read` |
| `get_my_resume` | reads | `GET /v1/resume`, `GET /v1/resume/file`, `GET /v1/submissions/{submission_id}/resume` | `jooya.settings:read` |
| `delete_my_resume` | gives a link; the person presses the button | `DELETE /v1/resume` | `jooya.settings:read` |
| `get_jooya_status` | reads | `GET /v1/emergency/status` | `jooya.applications:read` |
| `resume_jooya` | gives a link; the person presses the button | `POST /v1/emergency/resume` | `jooya.applications:read` |
| `list_next_steps` | reads | `GET /v1/advice` | `jooya.applications:read` |
| `hide_next_step` | changes the person's own data | `POST /v1/advice/hide` | `jooya.settings:write` |
| `list_weekly_reports` | reads | `GET /v1/reports/weekly` | `jooya.applications:read` |
| `list_activity` | reads | `GET /v1/activity` | `jooya.applications:read` |
| `export_my_data` | gives a link; the person presses the button | `GET /v1/me/export` | `jooya.settings:read` |
| `delete_my_data` | gives a link; the person presses the button | `DELETE /v1/me` | `jooya.settings:read` |

## Routes without a tool

| Route | Reason |
|---|---|
| `POST /v1/approvals/{card_id}/questions` | The signed-in applicant adds blank questions for manual entry without asking an agent. |
| `POST /v1/opportunities/several/{receipt_id}/undo` | Only the signed-in person can undo a selection they made on the openings page. |
| `POST /v1/submissions/{submission_id}/retry` | Only the signed-in applicant can retry delivery after confirming the reviewed résumé. |
| `POST /v1/searches/read` | The assistant itself turns a sentence into a search. |
| `POST /v1/rules/read` | The assistant itself turns a sentence into a rule. |
| `POST /v1/chat/confirm` | `set_up_jooya` saves the same answers. |
| `POST /v1/chat/voice` | Raw audio. The assistant has its own voice input. |
| `GET /v1/imports/{handoff_id}` | Starts with the person's click in Vitrin and a one-time code. |
| `POST /v1/imports/{handoff_id}/accept` | Starts with the person's click in Vitrin and a one-time code. |
| `POST /v1/approvals/{card_id}/chat-decision` | Core's address for one press of a button in a chat. |
| `GET /v1/offer-handovers/{handover}` | Separ's address for a one-time code. |
| `POST /v1/miniapp/session` | Sign-in. |
| `PUT /v1/seekers/me/letters` | Set once on the page; the profile tool shows it. |
