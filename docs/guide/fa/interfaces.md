# جویا · رابط‌ها

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md) · [English](../en/interfaces.md)

یک موقعیت از جریان و یک رزومه از ویترین انتخاب کنید. سابقهٔ درخواست در جویا می‌ماند. نسخهٔ نهایی و دستورالعمل مقصد را صاحب حساب بررسی می‌کند.

<p align="center"><img src="../figures/connections.svg" alt="اتصال و تبادل رویداد" width="496"></p>

برای هر درخواست از نشانی سرویس همان محیط و توکن مختص مخاطب آن استفاده کنید. الگوی مسیر را با شناسهٔ پروندهٔ مجاز پر کنید. روش، پارامترها و پاسخ را در مرجع تعاملی بخوانید.

[مرجع تعاملی](../../../apps/web/public/reference/index.html) · [اتصال‌ها](../../explore.html?lang=fa#connections) · [فیلتر ابزارها](../../explore.html?lang=fa#tools)

## دامنه‌های دسترسی

خط تیره یعنی این ویژگی در شرح عمومی آن دامنه ثبت نشده است. مجوز مؤثر را در نشست جاری بررسی کنید.

| دامنه | کاربرد | دستیار | فقط کارکنان |
| --- | --- | --- | --- |
| `jooya.opportunities:read` | دیدن فرصت‌های پیشنهادی | بله | — |
| `jooya.opportunities:write` | جست‌وجو، ذخیره و رد فرصت | بله | — |
| `jooya.applications:read` | دیدن درخواست‌های آماده و ارسال‌شده | بله | — |
| `jooya.applications:write` | آماده کردن درخواست | بله | — |
| `jooya.approvals:read` | دیدن موارد منتظر تأیید | بله | — |
| `jooya.approvals:write` | تأیید یا رد درخواست | — | — |
| `jooya.chat:write` | گفت‌وگو با جویا | بله | — |
| `jooya.control:write` | توقف و ادامهٔ کار جویا | بله | — |
| `jooya.autonomy:write` | تغییر سطح اختیار جویا | — | — |
| `jooya.settings:read` | دیدن معیارهای جست‌وجو | بله | — |
| `jooya.settings:write` | تغییر معیارها و کارفرمایان مسدود | بله | — |

## ابزارهای MCP

<p align="center"><img src="../figures/tools.svg" alt="گردش کار و ابزارها" width="496"></p>

ردیف‌ها کلاس هر ابزار را نشان می‌دهند. برای هر تغییر ابتدا سیاست همان ابزار و مراحل تأیید را بخوانید.

| ابزار | نوع | نیاز به فعال‌سازی در مرجع |
| --- | --- | --- |
| `jooya.add_fact` | `read` | خیر |
| `jooya.approve_or_reject_application` | `read` | خیر |
| `jooya.change_permission` | `read` | خیر |
| `jooya.compare_job_offer` | `read` | خیر |
| `jooya.delete_fact` | `read` | خیر |
| `jooya.delete_my_data` | `read` | خیر |
| `jooya.delete_my_resume` | `read` | خیر |
| `jooya.export_my_data` | `read` | خیر |
| `jooya.get_application` | `read` | خیر |
| `jooya.get_company_facts` | `read` | خیر |
| `jooya.get_job_search` | `read` | خیر |
| `jooya.get_jooya_status` | `read` | خیر |
| `jooya.get_my_limits` | `read` | خیر |
| `jooya.get_my_profile` | `read` | خیر |
| `jooya.get_my_resume` | `read` | خیر |
| `jooya.get_opportunity` | `read` | خیر |
| `jooya.get_waiting_approval` | `read` | خیر |
| `jooya.list_activity` | `read` | خیر |
| `jooya.list_blocked_employers` | `read` | خیر |
| `jooya.list_facts` | `read` | خیر |
| `jooya.list_job_searches` | `read` | خیر |
| `jooya.list_jooya_applications` | `read` | خیر |
| `jooya.list_jooya_opportunities` | `read` | خیر |
| `jooya.list_next_steps` | `read` | خیر |
| `jooya.list_overnight_openings` | `read` | خیر |
| `jooya.list_rules` | `read` | خیر |
| `jooya.list_saved_searches` | `read` | خیر |
| `jooya.list_waiting_approvals` | `read` | خیر |
| `jooya.list_weekly_reports` | `read` | خیر |
| `jooya.mark_application_sent` | `read` | خیر |
| `jooya.resume_jooya` | `read` | خیر |
| `jooya.search_records` | `read` | خیر |
| `jooya.try_rule` | `read` | خیر |
| `jooya.try_saved_search` | `read` | خیر |
| `jooya.unblock_employer` | `read` | خیر |
| `jooya.add_employer_questions` | `write` | خیر |
| `jooya.ask_jooya` | `write` | خیر |
| `jooya.block_employer` | `write` | خیر |
| `jooya.cancel_application` | `write` | خیر |
| `jooya.change_letter` | `write` | خیر |
| `jooya.check_job_posting` | `write` | خیر |
| `jooya.create_rule` | `write` | خیر |
| `jooya.create_saved_search` | `write` | خیر |
| `jooya.delete_rule` | `write` | خیر |
| `jooya.delete_saved_search` | `write` | خیر |
| `jooya.dismiss_opportunity` | `write` | خیر |
| `jooya.explain_match` | `write` | خیر |
| `jooya.hide_next_step` | `write` | خیر |
| `jooya.pause_jooya` | `write` | خیر |
| `jooya.prepare_application` | `write` | خیر |
| `jooya.remove_employer_question` | `write` | خیر |
| `jooya.save_opportunity` | `write` | خیر |
| `jooya.search_jobs_now` | `write` | خیر |
| `jooya.set_up_jooya` | `write` | خیر |
| `jooya.stop_job_search` | `write` | خیر |
| `jooya.suggest_letter` | `write` | خیر |
| `jooya.undo_job_search` | `write` | خیر |
| `jooya.update_rule` | `write` | خیر |
| `jooya.update_saved_search` | `write` | خیر |
| `jooya.write_follow_up` | `write` | خیر |

## رویدادها

| مسیر | نام‌های ثبت‌شده |
| --- | --- |
| انتشار | `jooya.match.found`, `jooya.application.prepared`, `jooya.application.submitted`, `jooya.report.sent` |
| مصرف | `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked`, `core.entitlement.changed`, `core.approval.decided`, `core.application.status_changed`, `core.application.withdrawn`, `core.job.closed`, `jaryan.job.closed`, `jaryan.alert.matched`, `vitrin.resume.exported` |
| وب‌هوک | — |

پیش از تکرار تحویل، شناسهٔ رویداد و وضعیت مقصد را با هم ببینید. مشخصات یک رویداد به معنای وجود اتصال فعال در محیط شما نیست.

## عملیات HTTP

| روش | مسیر | عنوان در قرارداد |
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

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md)
