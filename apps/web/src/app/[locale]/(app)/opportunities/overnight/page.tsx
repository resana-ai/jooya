import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { Clock, FileText, History, X } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { EvidenceList } from "@/components/evidence";
import { HuntRun } from "@/components/hunt-steps";
import { Section } from "@/components/parts";
import { Score } from "@/components/score";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { dismissOpportunity, prepareLetter } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("overnight");

export default async function OvernightPage({ params }: PageProps) {
  await pageLocale(params);
  const me = await withProfile();
  const t = await getTranslations("overnight");
  const o = await getTranslations("opportunities");
  const f = formatter(await getLocale());
  const { runs = [], openings = [] } = unwrap(await (await api()).GET("/v1/opportunities/overnight"));
  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: o("title"), href: "/opportunities" }, { label: t("title") }]}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
        title={t("title")}
        description={runs[0] ? t("description", { time: f.dateTime(runs[0].created_at) }) : t("first")}
      />
      {openings.length ? (
        <ul className="grid gap-5">
          {openings.map((item) => (
            <li key={item.id}>
              <Section
                title={
                  <AppLink href={`/opportunities/${item.id}`} className="hover:underline">
                    <bdi>{item.title}</bdi>
                  </AppLink>
                }
                description={f.list([item.company_name || o("unnamed"), item.city, item.salary_floor ? o("from", { amount: f.money(item.salary_floor) }) : o("noPay")])}
                actions={<Score value={item.match_score} />}
              >
                <EvidenceList items={item.evidence} />
                <div className="flex flex-wrap gap-2 border-t border-line pt-4">
                  {item.approval_card_id ? (
                    <Button asChild>
                      <AppLink href={`/approvals/${item.approval_card_id}`}>
                        <FileText aria-hidden /> {o("readLetter")}
                      </AppLink>
                    </Button>
                  ) : (
                    <ActionButton action={prepareLetter} fields={{ id: item.id }} disabled={me.status === "paused"}>
                      <FileText aria-hidden /> {o("prepare")}
                    </ActionButton>
                  )}
                  <ActionButton action={dismissOpportunity} fields={{ id: item.id }} variant="outline" success={o("dismissed")}>
                    <X aria-hidden /> {o("dismiss")}
                  </ActionButton>
                </div>
              </Section>
            </li>
          ))}
        </ul>
      ) : (
        <Card>
          <EmptyState
            art="search"
            product={BRAND_ID}
            locale={f.locale}
            title={t(runs.length ? "nothing" : "empty")}
            description={t(runs.length ? "nothingBody" : "emptyBody")}
            actions={
              <Button asChild variant="outline">
                <AppLink href="/settings/searches"><Clock aria-hidden /> {t("times")}</AppLink>
              </Button>
            }
          />
        </Card>
      )}
      {runs.length ? (
        <div className="mt-5">
          <Section icon={<History aria-hidden />} title={t("runs")}>
            <ul className="divide-y divide-line">
              {runs.map((run) => (
                <li key={run.id} className="py-4 first:pt-0 last:pb-0">
                  <HuntRun run={run} link />
                </li>
              ))}
            </ul>
          </Section>
        </div>
      ) : null}
    </>
  );
}
