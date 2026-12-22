import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { CopyButton } from "@resana/ui/copy-button";
import { PageHeader } from "@resana/ui/page-header";
import { Briefcase, Check, Clock, ContactRound, Download, FileText, History, ListTodo, Mail, MessageCircleQuestion, Paperclip, PenLine } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { ApplicationReceipt, ReceiptTimeline } from "@/components/application-receipt";
import { AppLink } from "@/components/app-link";
import { Countdown, Refresh } from "@/components/live";
import { Facts, Section } from "@/components/parts";
import { ProductFigure } from "@/components/product-figure";
import { Status } from "@/components/status";
import { applicationResume } from "@/lib/api/application-resume";
import { api } from "@/lib/api/client";
import { optional, unwrap } from "@/lib/api/server";
import { applicationHistory } from "@/lib/application-history";
import { env } from "@/lib/env";
import { formatter } from "@/lib/format";
import { markFollowupSent, markSent, proposeFollowup, retryApplication } from "@/lib/mutations";
import { publicUrl } from "@/lib/oidc";
import { productName } from "@/lib/products";
import { pageLocale, recordId, type RecordProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";
import { applicationStatus, inTransit, reasonCode } from "@/lib/view";
import { StepHelp } from "./step-help";
import { TakeBack } from "./take-back";

export const generateMetadata = titled("applications");

export default async function ApplicationPage({ params, searchParams }: RecordProps) {
  await pageLocale(params);
  const id = await recordId(params);
  const { suffix } = applicationHistory(await searchParams);
  const me = await withProfile();
  const t = await getTranslations("applications");
  const f = formatter(await getLocale());
  const { submission: s, package: approved, employer_updates: updates, assisted_package: assisted, text, resume: sentResume, followup_card_id: followup, followup_text: followupText } = unwrap(
    await (await api()).GET("/v1/submissions/{submission_id}/package", { params: { path: { submission_id: id } } }),
  );
  const canRetry = s.status === "awaiting_user" && (s.status_reason === "review_delivery" || s.status_reason === "org_not_installed");
  const resume = s.status === "awaiting_user" && !canRetry ? optional(await (await api()).GET("/v1/resume")) : null;
  const reviewed = canRetry ? await applicationResume() : undefined;
  const sameVersion = reviewed !== undefined && (reviewed?.id ?? null) === (approved.resume_asset_id ?? null);
  const direct = s.channel === "resana_apply";
  const withdrawn = s.external_status === "withdrawn";
  const stopped = s.external_status === "consent_revoked" || s.status_reason === "consent_revoked";
  const closed = stopped || withdrawn || s.external_status === "rejected" || s.external_status === "hired";
  const delivered = direct && s.status === "submitted" && !!s.external_id && !withdrawn && !stopped;
  const reason = reasonCode(s.status_reason);
  const why = reason ? (t.has(`reasons.${reason}`) ? t(`reasons.${reason}` as "reasons.other") : t("reasons.other")) : null;
  const contact = s.recipient ?? (typeof assisted?.contact_target === "string" ? assisted.contact_target : null);
  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: t("title"), href: `/applications${suffix}#application-${id}` }, { label: s.job_title }]}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
        title={s.job_title}
        description={s.company_name}
        meta={<Status value={applicationStatus(s)} />}
      />
      {s.status === "submitted" ? (
        <ApplicationReceipt
          submission={s}
          employer_updates={updates}
          manage={direct ? publicUrl(new URL("/account/applications", env().OIDC_ISSUER).toString()) : undefined}
        />
      ) : null}
      <div className="grid min-w-0 items-start gap-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <div className="grid min-w-0 gap-5 lg:order-2">
          {applicationStatus(s) === "elapsed" ? (
            <Alert title={t("windowOver")}>
              {t("elapsedBody")}
              <Refresh seconds={30} />
            </Alert>
          ) : s.status === "veto_window" && s.veto_until ? (
            <Section icon={<Clock aria-hidden />} title={t("window")}>
              <p className="text-3xl font-semibold">
                <Countdown until={s.veto_until} />
              </p>
              <p className="text-sm text-muted">{t("windowBody", { time: f.dateTime(s.veto_until) })}</p>
              <TakeBack id={id} employer={s.company_name} job={s.job_title} />
            </Section>
          ) : null}
          {inTransit(s) ? (
            <Alert title={t("queued")}>
              {why ?? t("queuedBody")}
              <Refresh />
            </Alert>
          ) : null}
          {s.status === "cancelled" ? <Alert title={t("wasCancelled")}>{why}</Alert> : null}
          {s.status === "failed" ? <Alert tone="danger" title={t("failed")}>{why}</Alert> : null}
          {s.status === "draft" ? <Alert tone="warning" title={t("draft")} /> : null}
          {canRetry ? (
            <Section icon={<Mail aria-hidden />} title={t("retryTitle")} description={why ?? undefined}>
              {sameVersion ? (
                <>
                  <p className="text-sm leading-6">{t("retryReview", { employer: s.company_name, name: reviewed?.filename ?? t("noFile") })}</p>
                  <ActionButton
                    action={retryApplication}
                    fields={{ id, resumeVersion: reviewed?.id ?? "" }}
                    disabled={me.status === "paused"}
                    confirm={{
                      title: t("retryTitle"),
                      description: <span className="grid gap-3">
                        <span>{t("retryReview", { employer: s.company_name, name: reviewed?.filename ?? t("noFile") })}</span>
                        <span className="max-h-52 overflow-y-auto whitespace-pre-line rounded-md border border-line p-3 [overflow-wrap:anywhere]" dir="auto">{text}</span>
                      </span>,
                      label: t("retrySend"),
                    }}
                  >
                    <Mail aria-hidden /> {t("retrySend")}
                  </ActionButton>
                </>
              ) : (
                <Alert tone="warning" title={t(reviewed === undefined ? "checkFile" : "fileChanged")} />
              )}
              <Button variant="outline" asChild>
                <AppLink href={`/opportunities/${s.opportunity_id}`}>{t("backToJob")}</AppLink>
              </Button>
            </Section>
          ) : s.status === "awaiting_user" ? (
            <Section icon={<Mail aria-hidden />} title={t("sendYourself")} description={why ?? undefined}>
              {contact ? (
                <div className="grid gap-2">
                  <p className="text-sm">
                    {t("contact")} <bdi dir="ltr" className="font-medium">{contact}</bdi>
                  </p>
                  {s.status_reason === "questions_required" && /^https?:\/\//i.test(contact) ? (
                    <Button asChild><a href={contact} rel="noreferrer noopener" target="_blank">{t("answerAtSource")}</a></Button>
                  ) : null}
                  <CopyButton text={contact} label={t("copyContact")} className="justify-self-start" />
                </div>
              ) : (
                <p className="text-sm text-muted">{t("noContact")}</p>
              )}
              <CopyButton text={text} label={t("copyLetter")} className="justify-self-start" />
              {resume ? (
                <Button asChild variant="outline" size="sm" className="justify-self-start">
                  {/* a download from the route handler, not a page */}
                  <a href="/api/resume">
                    <Download aria-hidden /> {t("downloadResume")}
                  </a>
                </Button>
              ) : null}
              {resume ? (
                <ActionButton action={markSent} fields={{ id, resume: "yes" }} success={t("marked")} confirm={{ title: t("markSentResume"), description: t("markSentResumeBody", { name: resume.name }), label: t("markSentResume") }}>
                  <Check aria-hidden /> {t("markSentResume")}
                </ActionButton>
              ) : null}
              <ActionButton action={markSent} fields={{ id }} variant={resume ? "outline" : "primary"} success={t("marked")} confirm={{ title: t(resume ? "markSentPlain" : "markSent"), description: t("markSentBody"), label: t(resume ? "markSentPlain" : "markSent") }}>
                <Check aria-hidden /> {t(resume ? "markSentPlain" : "markSent")}
              </ActionButton>
            </Section>
          ) : null}
          {s.next_step && !closed ? (
            <Section icon={<ListTodo aria-hidden />} title={t(`step.${s.next_step.kind}`)} description={t("stepSource", { product: productName(s.next_step.source, f.locale) })}>
              <p className="text-lg font-semibold">{t(`step.${s.next_step.kind}_${s.next_step.state}` as "step.interview_scheduled")}</p>
              {s.next_step.at && s.next_step.state !== "cancelled" ? (
                <p>
                  {t(s.next_step.kind === "offer" ? "answerBy" : "startsAt")} <time dateTime={s.next_step.at}>{f.day(s.next_step.at)}{s.next_step.kind === "offer" ? null : `، ${f.time(s.next_step.at)}`.replace("،", f.locale === "fa" ? "،" : ",")}</time>
                </p>
              ) : null}
            </Section>
          ) : null}
          <Suspense fallback={null}>
            <StepHelp id={id} opening={s.opportunity_id} offer={!closed && (s.external_status === "offer" || s.next_step?.kind === "offer")} interview={!closed && (s.next_step?.kind === "interview" || s.external_status === "interview") && s.next_step?.state !== "cancelled"} />
          </Suspense>
          {s.status === "submitted" && !closed && !["rejected", "hired", "interview", "offer"].includes(s.external_status ?? "") ? (
            <Section icon={<MessageCircleQuestion aria-hidden />} title={t("followup")} description={t(followupText && s.followup_status !== "sent" ? "followupReady" : s.followup_status === "sent" ? "followupSent" : s.followup_status === "rejected" ? "followupDropped" : "followupBody")}>
              {followup ? (
                <Button asChild variant="outline">
                  <AppLink href={`/approvals/${followup}`}><FileText aria-hidden /> {t("followupRead")}</AppLink>
                </Button>
              ) : followupText ? (
                <>
                  <p dir="auto" className="whitespace-pre-line text-sm leading-7">
                    {followupText}
                  </p>
                  {s.followup_status === "sent" ? null : (
                    <div className="flex flex-wrap gap-2">
                      <CopyButton text={followupText} label={t("followupCopy")} />
                      <ActionButton action={markFollowupSent} fields={{ id }} size="sm" success={t("marked")}>
                        <Check aria-hidden /> {t("markSent")}
                      </ActionButton>
                    </div>
                  )}
                </>
              ) : s.followup_status ? null : (
                <ActionButton action={proposeFollowup} fields={{ id }} variant="outline" disabled={me.status === "paused"}>
                  <PenLine aria-hidden /> {t("followupWrite")}
                </ActionButton>
              )}
            </Section>
          ) : null}
          <Section icon={<History aria-hidden />} title={t("course")}>
            <ReceiptTimeline submission={s} employer_updates={updates} />
            <Facts
              items={[
                [t("how"), t(direct ? "viaResana" : "viaYou")],
                ...(sentResume ? ([[t("withResume"), <bdi key="resume">{sentResume.name}</bdi>]] as [string, ReactNode][]) : []),
              ]}
            />
            {sentResume?.available ? (
              <Button asChild variant="outline" size="sm" className="justify-self-start">
                <a href={`/api/resume?application=${id}`}>
                  <Download aria-hidden /> {t("downloadSentResume")}
                </a>
              </Button>
            ) : null}
            <Button asChild variant="outline" size="sm" className="justify-self-start">
              <AppLink href={`/opportunities/${s.opportunity_id}`}><Briefcase aria-hidden /> {t("job")}</AppLink>
            </Button>
          </Section>
        </div>
        <div className="grid min-w-0 content-start gap-5">
          <Section icon={<FileText aria-hidden />} title={t("letter")}>
            <p dir="auto" className="max-w-prose whitespace-pre-line leading-8 wrap-anywhere">
              {text}
            </p>
            {delivered ? (
              <div className="grid gap-2 border-t border-line pt-4">
                <h3 className="text-sm font-semibold">{t("sharedWith")}</h3>
                <ul className="grid gap-2 text-sm leading-6 text-muted">
                  <li className="flex items-start gap-2">
                    <ContactRound aria-hidden className="mt-1 size-4 shrink-0" />
                    {t("sharedDetails")}
                  </li>
                  <li className="flex items-start gap-2">
                    <Paperclip aria-hidden className="mt-1 size-4 shrink-0" />
                    {t(approved.resume_asset_id ? "reviewedFile" : "noFile")}
                  </li>
                </ul>
              </div>
            ) : null}
          </Section>
          {s.status === "submitted" ? <ProductFigure panel scene="applications" /> : null}
        </div>
      </div>
    </>
  );
}
