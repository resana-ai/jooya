# Jooya · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

Review a saved opening, compare the job description with a selected résumé and prepare a short application. Check the employer, recipient, document version and letter before making the final decision.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Say what you look for](features.md#topic-start) | Sign in with your Resana account. You need at least one job title and one skill. |
| [Search for openings](features.md#topic-hunt) | Jooya must not be stopped. It searches openings published on Resana. |
| [Check a posting from another site](features.md#topic-score-posting) | Have the text of the posting, or its address on a site Jooya can read. |
| [Prepare and change a letter](features.md#topic-letter) | Enter your skills and work history under About me. The letter may use nothing else about you. |
| [Approve or reject](features.md#topic-approve) | Only you can approve a waiting letter. Check the employer, selected answers, profile and contact sharing, and the saved résumé version. |
| [Cancel before it is sent](features.md#topic-cancel) | Choose a cancellation window when you approve. Today shows the nearest deadlines first. |
| [Send an application yourself](features.md#topic-send-yourself) | The employer is not on Resana, or does not take applications from Jooya. |
| [Stop and start again](features.md#topic-stop) | The Stop button is at the top of every page after you have started. |
| [Use the chat](features.md#topic-chat) | Sign in. To record your voice, allow the microphone in the browser. |
| [Download or delete your data](features.md#topic-data) | Sign in and open Account and data. |
| [See what a search did](features.md#topic-history) | At least one search must have run. |
| [Review Copilot permissions](features.md#topic-copilot-permissions) | Sign in with your own account. Only Resana Copilot can request these permissions for Jooya. |

![Jooya](../../images/workspace.png)

Jooya records drafts, approvals and the delivery state separately. Review the company, résumé and message before approval. An approved draft can still be waiting to send.

<a id="topic-start"></a>

## Say what you look for

<p align="center"><img src="../figures/guide-start.svg" alt="Say what you look for" width="496"></p>

Sign in with your Resana account. You need at least one job title and one skill.

### Steps

1. Fill in the form with the job title, city, way of working and minimum pay, or press Answer in a chat and reply to the questions one by one.
2. Name the employers who must not hear from you.

### Worked example

Arman is looking for a remote Python role. He adds his current employer, Fieldstone Books, to Blocked employers so his search will skip that company.

On Today, open What I look for and check that remote work is selected. Check the exact company name in Blocked employers before searching.

### Check the result

The Today page opens. Change your answers at any time under What I look for.

> **Field note**
>
> If setup won’t finish, enter a role and a skill in their own fields. Putting both in the job title leaves the skill list empty.

### Related API operations and tools

- [`POST /v1/seekers/onboard`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fseekers%2Fonboard)
- [`GET /v1/seekers/me`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fseekers%2Fme)
- [`GET /v1/seekers/me/blocked-employers`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fseekers%2Fme%2Fblocked-employers)
- [`jooya.get_my_profile`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.get_my_profile)
- [`jooya.list_blocked_employers`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.list_blocked_employers)

[Interactive chapter](../../explore.html?lang=en#guide/start) · [All features](features.md)

<a id="topic-hunt"></a>

## Search for openings

<p align="center"><img src="../figures/guide-hunt.svg" alt="Search for openings" width="496"></p>

Jooya must not be stopped. It searches openings published on Resana.

### Steps

1. Press Search now on Today or Openings, or wait for the daily search.
2. Open an opening to see how well it fits, which required skills you have and which you have not mentioned.
3. Select openings on this page to save or dismiss them together.
4. Undo immediately or from recent activity on Today.
5. For seven days, this restores the previous status and reason on openings you have not changed again.

### Worked example

Leila dismisses three design openings together, then notices one was remote. She uses Undo on the group before changing any of those openings individually.

Find the remote opening in its previous list and save it on its own. The other two can now be dismissed together.

### Check the result

If nothing is found, add a city, lower the pay or lower the fit under What I look for, then search again.

> **Field note**
>
> If Undo skips one opening, check its current status. A later change to that opening takes precedence over the earlier group edit.

### Related API operations and tools

- [`POST /v1/opportunities/several`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2Fseveral)
- [`POST /v1/opportunities/several/{receipt_id}/undo`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2Fseveral%2F%7Breceipt_id%7D%2Fundo)
- [`POST /v1/opportunities/{opp_id}/save`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2F%7Bopp_id%7D%2Fsave)
- [`jooya.list_jooya_opportunities`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.list_jooya_opportunities)
- [`jooya.save_opportunity`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=write+jooya.save_opportunity)

[Interactive chapter](../../explore.html?lang=en#guide/hunt) · [All features](features.md)

<a id="topic-score-posting"></a>

## Check a posting from another site

<p align="center"><img src="../figures/guide-score-posting.svg" alt="Check a posting from another site" width="496"></p>

Have the text of the posting, or its address on a site Jooya can read.

### Steps

1. Open Check a posting from another site on the Openings page, paste the text and press Check it.
2. Jooya opens the result as an opening of its own.

### Worked example

A job page for a transit data analyst opens only after sign-in. Nika pastes the posting itself, including the employer name and the SQL and Python requirements.

Open the result and compare the employer and both requirements with the original. If Python is missing from Nika’s profile, decide whether she can document it before drafting.

### Check the result

If the address cannot be read, paste the full text. Jooya cannot send this application itself; it prepares the letter for you to send.

> **Field note**
>
> If the score includes skills from unrelated roles, paste just one vacancy, including its responsibilities and requirements.

### Related API operations and tools

- [`POST /v1/opportunities/evaluate-external`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2Fevaluate-external)
- [`GET /v1/opportunities/{opp_id}`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fopportunities%2F%7Bopp_id%7D)
- [`jooya.check_job_posting`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=write+jooya.check_job_posting)
- [`jooya.explain_match`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=write+jooya.explain_match)

[Interactive chapter](../../explore.html?lang=en#guide/score-posting) · [All features](features.md)

<a id="topic-letter"></a>

## Prepare and change a letter

<p align="center"><img src="../figures/guide-letter.svg" alt="Prepare and change a letter" width="496"></p>

Enter your skills and work history under About me. The letter may use nothing else about you.

### Steps

1. Choose Prepare a letter on the opening.
2. Write from my facts lets you choose the statements, role and personal introduction to include.
3. For screening questions, choose Answer myself to leave each response blank, or Suggest answers for help.
4. Review each answer and check only those you want to send.

### Worked example

A library asks about Kian’s experience building search tools. In Write from my facts he chooses his catalogue project. He leaves a separate question about his start date for himself.

Read the draft and look for the catalogue example. Leave the start date blank until Kian knows it. The letter should still be waiting for his decision.

### Check the result

Bring back the previous text undoes a draft. Choose Rewrite with AI for a new version in Persian or English. If it cannot finish, you can keep editing. None of these choices approves or sends your letter.

> **Field note**
>
> If a rewrite misses your strongest example, check About me and select that fact yourself. Review the opening sentence before applying the change.

### Related API operations and tools

- [`POST /v1/opportunities/{opp_id}/prepare`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2F%7Bopp_id%7D%2Fprepare)
- [`GET /v1/approvals/pending`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fapprovals%2Fpending)
- [`PUT /v1/approvals/{card_id}/letter`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=put+%2Fv1%2Fapprovals%2F%7Bcard_id%7D%2Fletter)
- [`jooya.prepare_application`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=write+jooya.prepare_application)
- [`jooya.get_waiting_approval`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.get_waiting_approval)

[Interactive chapter](../../explore.html?lang=en#guide/letter) · [All features](features.md)

<a id="topic-approve"></a>

## Approve or reject

<p align="center"><img src="../figures/guide-approve.svg" alt="Approve or reject" width="496"></p>

Only you can approve a waiting letter. Check the employer, selected answers, profile and contact sharing, and the saved résumé version.

### Steps

1. Choose a cancellation window if needed.
2. Review the full text, then select Approve and send.
3. A changed résumé requires fresh review.

### Worked example

Tara reviews a designer application in Resana. She chooses the portfolio résumé and approves the exact version shown. Her connection drops as she confirms.

Use Check application status. If a receipt exists for this designer role, open it and check the employer and timing before taking any further action.

### Check the result

If the response is lost, choose Check application status. This reads the existing receipt without submitting again. The application page shows replies and next steps.

> **Field note**
>
> If the confirmation no longer matches the résumé, reopen the waiting application and compare the file and answers before approving.

### Related API operations and tools

- [`POST /v1/approvals/{card_id}/decision`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fapprovals%2F%7Bcard_id%7D%2Fdecision)
- [`GET /v1/approvals/{card_id}/summary`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fapprovals%2F%7Bcard_id%7D%2Fsummary)
- [`GET /v1/submissions`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions)
- [`jooya.get_application`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.get_application)

[Interactive chapter](../../explore.html?lang=en#guide/approve) · [All features](features.md)

<a id="topic-cancel"></a>

## Cancel before it is sent

<p align="center"><img src="../figures/guide-cancel.svg" alt="Cancel before it is sent" width="496"></p>

Choose a cancellation window when you approve. Today shows the nearest deadlines first.

### Steps

1. Open the application and select Cancel the application before time runs out.
2. Once the deadline passes, Today lists these applications separately until delivery settles.

### Worked example

During the cancellation window, Sam learns a role has moved to a different city. He opens that application and cancels before the deadline.

Check that the application now shows cancellation. If the receipt already shows submission, use the Resana withdrawal option and review the data-sharing choice separately.

### Check the result

After submission, open Manage applications in Resana on your receipt and confirm withdrawal there. Stopping data sharing and withdrawing an application are separate actions. The receipt stays available in both cases.

> **Field note**
>
> If the cancellation button is gone, read the latest delivery status first. Use withdrawal in Resana for an application already delivered.

### Related API operations and tools

- [`GET /v1/submissions`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions)
- [`POST /v1/submissions/{submission_id}/veto-cancel`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fsubmissions%2F%7Bsubmission_id%7D%2Fveto-cancel)
- [`jooya.get_application`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.get_application)
- [`jooya.cancel_application`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=write+jooya.cancel_application)

[Interactive chapter](../../explore.html?lang=en#guide/cancel) · [All features](features.md)

<a id="topic-send-yourself"></a>

## Send an application yourself

<p align="center"><img src="../figures/guide-send-yourself.svg" alt="Send an application yourself" width="496"></p>

The employer is not on Resana, or does not take applications from Jooya.

### Steps

1. Approve the letter, then copy the letter and the contact from the application page and send them from your own email.
2. Press I have sent it afterwards.

### Worked example

A bookshop asks for applications by email. Mina approves her letter, checks the shop’s contact and sends the letter from her own mailbox.

After the message appears in Sent, mark the application as sent by Mina in Jooya. Look for the bookshop’s reply in her mailbox.

### Check the result

The application is recorded as sent by you and counts in your limits. Jooya cannot see the employer’s reply.

> **Field note**
>
> If you copied a letter but can’t find it in your email’s Sent folder, check Drafts before marking it sent in Jooya.

### Related API operations and tools

- [`GET /v1/submissions/{submission_id}/package`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions%2F%7Bsubmission_id%7D%2Fpackage)
- [`POST /v1/submissions/{submission_id}/mark-sent`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fsubmissions%2F%7Bsubmission_id%7D%2Fmark-sent)
- [`jooya.get_application`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.get_application)
- [`jooya.mark_application_sent`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.mark_application_sent)

[Interactive chapter](../../explore.html?lang=en#guide/send-yourself) · [All features](features.md)

<a id="topic-stop"></a>

## Stop and start again

<p align="center"><img src="../figures/guide-stop.svg" alt="Stop and start again" width="496"></p>

The Stop button is at the top of every page after you have started.

### Steps

1. Press Stop, choose what stops and for how long, and confirm.
2. To continue, press Start again in the notice at the top.

### Worked example

With one application still waiting and another already sent, Reza decides to stop his search for a week. He selects Stop everything and reviews what will be cancelled.

After confirmation, check the stop notice and both applications. On resuming, revisit any opening Reza still wants because cancelled applications stay cancelled.

### Check the result

Applications that were not sent are cancelled and do not come back. Those already sent stay with the employers.

> **Field note**
>
> If an application is missing after you restart, check for a cancellation in its history. Review the opening again before preparing a replacement.

### Related API operations and tools

- [`POST /v1/emergency/stop`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Femergency%2Fstop)
- [`GET /v1/emergency/status`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Femergency%2Fstatus)
- [`POST /v1/emergency/resume`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Femergency%2Fresume)
- [`jooya.pause_jooya`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=write+jooya.pause_jooya)
- [`jooya.get_jooya_status`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.get_jooya_status)

[Interactive chapter](../../explore.html?lang=en#guide/stop) · [All features](features.md)

<a id="topic-chat"></a>

## Use the chat

<p align="center"><img src="../figures/guide-chat.svg" alt="Use the chat" width="496"></p>

Sign in. To record your voice, allow the microphone in the browser.

### Steps

1. Ask a question, paste a posting, or choose Search now or Stop everything.
2. Press the microphone, speak and press it again to finish.

### Worked example

While setting up her profile by chat, Leila says she wants remote design roles in Shiraz. The transcript shows a different city, so she types the correct city.

Read the final summary before confirming the profile. If the location still differs, restart the questions and give the corrected details.

### Check the result

Answers marked Written by AI may be wrong; check the opening itself. If your voice is not recognised, write the message.

> **Field note**
>
> If voice input changes a salary or company name, type those details and verify them against the posting before you continue.

### Related API operations and tools

- [`POST /v1/chat/voice`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fchat%2Fvoice)
- [`POST /v1/chat/turns`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fchat%2Fturns)
- [`POST /v1/chat/confirm`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=post+%2Fv1%2Fchat%2Fconfirm)

[Interactive chapter](../../explore.html?lang=en#guide/chat) · [All features](features.md)

<a id="topic-data"></a>

## Download or delete your data

<p align="center"><img src="../figures/guide-data.svg" alt="Download or delete your data" width="496"></p>

Sign in and open Account and data.

### Steps

1. Press Download my data to get a file.
2. To delete, press Delete my data and confirm.

### Worked example

Arman wants to keep a record of his spring search before removing his Jooya data. He downloads his file and opens it while he can still check the application list.

Find the spring application he needs in the download. If it is missing, postpone deletion. Deleting Jooya data cannot retrieve an application already sent to an employer.

### Check the result

Deleting cannot be undone. Sent applications stay with the employers and your Resana account is kept.

> **Field note**
>
> To take a break from daily searches without losing your history, use Stop. Reserve deletion for when you no longer need your Jooya records.

### Related API operations and tools

- [`GET /v1/me/export`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fme%2Fexport)
- [`GET /v1/submissions`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions)
- [`DELETE /v1/me`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=delete+%2Fv1%2Fme)
- [`jooya.export_my_data`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.export_my_data)

[Interactive chapter](../../explore.html?lang=en#guide/data) · [All features](features.md)

<a id="topic-history"></a>

## See what a search did

<p align="center"><img src="../figures/guide-history.svg" alt="See what a search did" width="496"></p>

At least one search must have run.

### Steps

1. Open All beside Last searches on Today.
2. Each search lists the job titles it asked for, how many postings each of your rules left out and how many were kept.

### Worked example

Two searches for mobile developers give Sam very different results. In Last searches he compares how many postings each search excluded for pay.

If the minimum pay explains the difference, change only that setting if Sam agrees. Compare the next search with the previous one using the same job title.

### Check the result

If a rule left out too much, change it under What I look for or Blocked employers and search again.

> **Field note**
>
> If results fell after several rule changes, compare two search reports. Adjust the rule that excluded the most suitable postings first.

### Related API operations and tools

- [`GET /v1/opportunities/hunts`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fopportunities%2Fhunts)
- [`GET /v1/opportunities/hunts/{run_id}`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fopportunities%2Fhunts%2F%7Brun_id%7D)
- [`PUT /v1/seekers/me/criteria`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=put+%2Fv1%2Fseekers%2Fme%2Fcriteria)
- [`jooya.list_job_searches`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.list_job_searches)
- [`jooya.get_job_search`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.get_job_search)

[Interactive chapter](../../explore.html?lang=en#guide/history) · [All features](features.md)

<a id="topic-copilot-permissions"></a>

## Review Copilot permissions

<p align="center"><img src="../figures/guide-copilot-permissions.svg" alt="Review Copilot permissions" width="496"></p>

Sign in with your own account. Only Resana Copilot can request these permissions for Jooya.

### Steps

1. Decide separately whether Copilot may prepare a draft, read your preferences or change search settings.
2. Review saved searches, rules and blocked employers before making changes.

### Worked example

Nika wants Copilot to explain why her saved search missed a remote role. She allows it to read her search settings and leaves permission to change them off.

Compare the reported city with the saved search. If it needs correction, Nika can edit the search herself in Jooya without granting permission to change other settings.

### Check the result

A draft is not sent. To send one, approve it yourself in Jooya or your verified chat. You control automatic actions and can revoke access in your Resana account.

> **Field note**
>
> If Copilot can read a rule but can’t edit it, review your search-settings permission or make that one change yourself in Jooya.

### Related API operations and tools

- [`GET /v1/searches`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Fsearches)
- [`GET /v1/rules`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=api&item=get+%2Fv1%2Frules)
- [`jooya.list_saved_searches`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.list_saved_searches)
- [`jooya.list_rules`](../../../apps/web/public/reference/index.html?lang=en&product=jooya&section=tools&item=read+jooya.list_rules)

[Interactive chapter](../../explore.html?lang=en#guide/copilot-permissions) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)
