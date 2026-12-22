import { AiProse } from "@resana/ui/ai";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { Bookmark, Briefcase, ExternalLink, FileText, Scale, Send, Sparkles, Target, X } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { Adviser } from "@/components/adviser";
import { EvidenceList } from "@/components/evidence";
import { SelectField } from "@/components/form-field";
import { Disclosure, Facts, Section } from "@/components/parts";
import { ProductFigure } from "@/components/product-figure";
import { Reasons } from "@/components/reasons";
import { Score } from "@/components/score";
import { Status } from "@/components/status";
import { Surroundings } from "@/components/surroundings";
import { Working } from "@/components/working";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { dismissOpportunity, prepareLetter, readOpening, saveOpportunity } from "@/lib/mutations";
import { pageLocale, recordId, type RecordProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("opportunities");

const REASONS = ["not_interested", "low_salary", "wrong_place", "wrong_role", "employer"] as const;

export default async function OpportunityPage({ params }: RecordProps) {
  await pageLocale(params);
  const id = await recordId(params);
  const me = await withProfile();
  const t = await getTranslations("opportunities");
  const evidence = await getTranslations("evidence");
  const common = await getTranslations("common");
  const f = formatter(await getLocale());
  const o = unwrap(await (await api()).GET("/v1/opportunities/{opp_id}", { params: { path: { opp_id: id } } }));
  const onResana = o.source === "core_search";
  const mode = t.has(`modes.${o.remote_type}`) ? t(`modes.${o.remote_type}` as "modes.remote") : null;
  const pay = o.salary_floor && o.salary_max ? t("range", { from: f.money(o.salary_floor), to: f.money(o.salary_max) }) : o.salary_floor ? t("from", { amount: f.money(o.salary_floor) }) : t("noPay");
  const undecided = ["discovered", "saved"].includes(o.status);
  const finished = ["closed", "rejected", "withdrawn", "consent_revoked", "hired"].includes(o.status);
  const missing = o.match?.missing ?? [];
  return (
    <>
      <div className="opening-intro">
        <div className="min-w-0">
          <PageHeader
            device={false}
            breadcrumbs={[{ label: t("title"), href: "/opportunities" }, { label: t("job") }]}
            renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
            title={o.title}
            description={f.list([o.company_name || t("unnamed"), o.city])}
            meta={<Status value={o.status} />}
          />
          <div className="flex flex-wrap items-center gap-3">
            {o.approval_card_id ? (
              <>
                <p className="basis-full text-sm leading-6 text-muted">{t("letterReady")}</p>
                <Button asChild>
                  <AppLink href={`/approvals/${o.approval_card_id}`}>
                    <FileText aria-hidden /> {t("readLetter")}
                  </AppLink>
                </Button>
              </>
            ) : undecided ? (
              <>
                <p className="basis-full text-sm leading-6 text-muted">{onResana ? t("prepareBody") : t("assistedBody")}</p>
                <ActionButton action={prepareLetter} fields={{ id }} disabled={me.status === "paused"}>
                  <FileText aria-hidden /> {t("prepare")}
                </ActionButton>
                {o.status === "discovered" ? (
                  <ActionButton action={saveOpportunity} fields={{ id }} variant="outline" success={common("saved")}>
                    <Bookmark aria-hidden /> {t("save")}
                  </ActionButton>
                ) : null}
              </>
            ) : o.submission_id ? (
              <Button asChild variant="outline">
                <AppLink href={`/applications/${o.submission_id}`}><Send aria-hidden /> {t("application")}</AppLink>
              </Button>
            ) : (
              <p className="basis-full text-sm leading-6 text-muted">{t("closed")}</p>
            )}
          </div>
        </div>
        <ProductFigure scene="opportunities" panel />
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="grid min-w-0 gap-5 lg:order-2">
          <Section icon={<Target aria-hidden />} title={t("why")} actions={<Score value={o.match_score} />}>
            <Reasons match={o.match} />
            <details className="text-sm text-muted">
              <summary className="w-fit cursor-pointer py-2 underline underline-offset-4">{t("fitDetails")}</summary>
              <p className="max-w-prose leading-6">{t("fitBody")}</p>
            </details>
            {missing.length ? (
              <p className="text-sm text-muted">
                {t("missingHint")}{" "}
                <AppLink href="/settings/facts" className="text-fg underline underline-offset-4">
                  {t("addFact")}
                </AppLink>
              </p>
            ) : null}
          </Section>
          {finished ? null : (
            <Suspense fallback={null}>
              <Adviser opening={id} />
            </Suspense>
          )}
          {undecided ? (
            <Disclosure title={t("dismiss")} description={t("dismissBody")}>
              <ActionForm action={dismissOpportunity} success={t("dismissed")} className="grid gap-4">
                <input type="hidden" name="id" value={id} />
                <SelectField name="reason" label={common("reason")} options={REASONS.map((value) => ({ value, label: t(`reasons.${value}`) }))} />
                <SubmitButton variant="outline" className="justify-self-start">
                  <X aria-hidden /> {t("dismiss")}
                </SubmitButton>
              </ActionForm>
            </Disclosure>
          ) : null}
        </div>
        <div className="grid min-w-0 gap-5">
          <Section icon={<Briefcase aria-hidden />} title={t("job")}>
            <Facts
              items={[
                [t("pay"), pay],
                [t("mode"), mode ?? "—"],
                [t("place"), o.city ?? "—"],
                [t("found"), f.date(o.created_at)],
                [t("source"), t(onResana ? "fromResana" : o.source === "jaryan_alert" ? "fromJaryan" : "fromYou")],
              ]}
            />
            {o.description ? (
              <div dir="auto" className="border-t border-line pt-4 leading-8 [overflow-wrap:anywhere]">
                <AiProse text={o.description} />
              </div>
            ) : null}
            {o.requirements?.length ? (
              <div>
                <SectionTitle as="h3" className="mb-2 text-sm font-medium">{t("requirements")}</SectionTitle>
                <ul className="flex flex-wrap gap-2">
                  {o.requirements.map((skill, index) => (
                    <li key={index} className="max-w-full rounded-md border border-line px-2 py-1 text-sm [overflow-wrap:anywhere]"><bdi>{skill}</bdi></li>
                  ))}
                </ul>
              </div>
            ) : null}
            {o.job_url ? (
              <a href={o.job_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 justify-self-start text-sm underline underline-offset-4">
                {t("original")} <ExternalLink aria-hidden className="size-4" />
              </a>
            ) : null}
          </Section>
          <Section
            icon={<Scale aria-hidden />}
            title={evidence("title")}
            description={evidence("body")}
            actions={
              finished || o.evidence?.some((reason) => reason.by === "model") ? null : (
                <ActionForm action={readOpening} className="grid justify-items-end gap-1">
                  <input type="hidden" name="id" value={id} />
                  <SubmitButton variant="outline" size="sm" disabled={me.status === "paused"}>
                    <Sparkles aria-hidden /> {evidence("read")}
                  </SubmitButton>
                  <Working />
                </ActionForm>
              )
            }
          >
            <EvidenceList items={o.evidence} />
          </Section>
          {finished ? null : (
            <Suspense fallback={null}>
              <Surroundings id={id} />
            </Suspense>
          )}
          {onResana ? null : (
            <Alert title={t("outside")}>
              {t("outsideBody")}
              {o.contacts?.length ? (
                <p className="mt-1">
                  {t("contacts")} <bdi dir="ltr">{o.contacts.join(", ")}</bdi>
                </p>
              ) : null}
            </Alert>
          )}
        </div>
      </div>
    </>
  );
}
