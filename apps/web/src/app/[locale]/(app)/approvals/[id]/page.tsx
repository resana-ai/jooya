import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { Check, ListChecks, Send } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { AppLink } from "@/components/app-link";
import { Facts, Section } from "@/components/parts";
import { redirect } from "@/i18n/navigation";
import { applicationResume } from "@/lib/api/application-resume";
import { api } from "@/lib/api/client";
import { optional, unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { aiEnabled, copilotContext } from "@/lib/copilot";
import { env } from "@/lib/env";
import { publicUrl } from "@/lib/oidc";
import { formatter } from "@/lib/format";
import { pageLocale, recordId, type RecordProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";
import { LetterDecision } from "./letter-decision";

export const generateMetadata = titled("approvals");

export default async function ApprovalPage({ params }: RecordProps) {
  await pageLocale(params);
  const id = await recordId(params);
  const me = await withProfile();
  const t = await getTranslations("approvals");
  const f = formatter(await getLocale());
  const card = unwrap(await (await api()).GET("/v1/approvals/pending", {
    params: { query: { card_id: id } },
  })).find((item) => item.id === id);
  if (!card) {
    const summary = optional(await (await api()).GET("/v1/approvals/{card_id}/summary", {
      params: { path: { card_id: id } },
    }));
    if (summary?.status === "approved" && summary.submission_id) {
      return redirect({ href: `/applications/${summary.submission_id}`, locale: f.locale });
    }
    const closed = summary?.status === "rejected";
    return (
      <Card>
        <EmptyState
          art="document"
          product={BRAND_ID}
          locale={f.locale}
          title={t(closed ? "closed" : "gone")}
          description={closed && summary ? t("closedBody", { employer: summary.company_name, job: summary.job_title }) : t("goneBody")}
          actions={
            <Button asChild variant="outline">
              <AppLink href="/applications"><Send aria-hidden /> {t("toApplications")}</AppLink>
            </Button>
          }
        />
      </Card>
    );
  }
  const direct = card.channel === "resana_apply" && card.kind === "application";
  const resume = direct ? await applicationResume() : undefined;
  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: t("title"), href: "/approvals" }, { label: card.job_title }]}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
        title={card.job_title}
        description={f.list([card.company_name, t(card.kind === "followup" ? "followup" : "application")])}
      />
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <LetterDecision
          confirm={card.confirm}
          id={id}
          letter={card.edited_payload ?? card.package?.cover_letter ?? ""}
          employer={card.company_name ?? ""}
          role={card.job_title ?? undefined}
          modelEnabled={aiEnabled()}
          kind={card.kind === "followup" ? "followup" : "application"}
          direct={direct}
          resume={resume}
          resumeUrl={direct ? publicUrl(new URL("/account/resume", env().OIDC_ISSUER).toString()) : undefined}
          paused={me.status === "paused"}
          answers={card.package?.answers}
          evidence={(card.facts ?? []).map((fact) => fact.content)}
          facts={copilotContext(me.org_id, me.orgs) ? (card.facts ?? []).map((fact) => fact.content) : null}
        />
        <div className="grid gap-5">
          <Section icon={<Send aria-hidden />} title={t("whatHappens")}>
            <Facts
              items={[
                [t("to"), <bdi key="to">{card.company_name}</bdi>],
                [t("how"), t(direct ? "viaResana" : "viaYou")],
                ...(card.recipient ? ([[t("contact"), <bdi key="contact" dir="ltr">{card.recipient}</bdi>]] as [string, ReactNode][]) : []),
              ]}
            />
            {direct ? (
              <div>
                <SectionTitle as="h3" className="mb-2 text-sm font-medium">{t("shares")}</SectionTitle>
                <ul data-review-shares="" className="grid gap-1.5 text-sm text-muted">
                  <li className="flex items-start gap-2">
                    <Check aria-hidden className="mt-0.5 size-4 shrink-0" /> {t("shareLetter")}
                  </li>
                  {(card.shares ?? []).filter((scope) =>
                    scope === "profile.basic" || scope === "contact" || (scope === "resume" && resume),
                  ).map((scope) => (
                    <li key={scope} className="flex items-start gap-2">
                      <Check aria-hidden className="mt-0.5 size-4 shrink-0" />
                      {scope === "resume" && resume ? <bdi className="wrap-anywhere">{resume.filename}</bdi> : scope === "contact" ? t("shareContact") : t("shareProfile")}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-sm text-muted">{t(card.kind === "followup" ? "followupBody" : "assistedBody")}</p>
            )}
          </Section>
          <Section icon={<ListChecks aria-hidden />} title={t("facts")} description={t("factsBody")}>
            {card.facts?.length ? (
              <ul className="grid gap-2 text-sm">
                {card.facts.map((fact, index) => (
                  <li key={index} dir="auto" className="rounded-control bg-surface-2 px-3 py-2">
                    {fact.content}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("noFacts")}</p>
            )}
            <AppLink href="/settings/facts" className="justify-self-start text-sm underline underline-offset-4">
              {t("editFacts")}
            </AppLink>
          </Section>
        </div>
      </div>
    </>
  );
}
