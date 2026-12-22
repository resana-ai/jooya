import { SectionTitle } from "@resana/ui/section-title";
import { ClipboardCheck } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { CompanyMark } from "@/components/company-mark";
import { CopilotReview } from "@/components/copilot-review";
import { Countdown } from "@/components/live";
import { FilterBar } from "@/components/filter-bar";
import { Pager } from "@/components/pager";
import { ProductFigure } from "@/components/product-figure";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { unwrap } from "@/lib/api/server";
import { APPLICATION_STATUSES, applicationHistory } from "@/lib/application-history";
import { BRAND_ID } from "@/lib/constants";
import { copilotContext } from "@/lib/copilot";
import { formatter } from "@/lib/format";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";
import { applicationStatus } from "@/lib/view";
import { RestoreRow } from "./restore-row";

export const generateMetadata = titled("applications");

const SIZE = 30;

type Application = components["schemas"]["SubmissionResponse"];

async function List({ title, items, suffix }: { title: string; items: Application[]; suffix: string }) {
  const f = formatter(await getLocale());
  if (!items.length) return null;
  return (
    <section className="grid gap-3">
      <SectionTitle className="font-semibold">{title}</SectionTitle>
      <Card>
        <ul className="divide-y divide-line">
          {items.map((item) => (
            <li key={item.id} className="relative flex flex-wrap items-center gap-x-5 gap-y-2 p-4 hover:bg-surface-2/60 sm:px-6">
              <CompanyMark name={item.company_name} />
              <div className="min-w-0 flex-1 basis-40">
                <AppLink id={`application-${item.id}`} href={`/applications/${item.id}${suffix}`} className="scroll-mt-32 font-medium after:absolute after:inset-0 target:underline target:underline-offset-4">
                  <bdi>{item.job_title}</bdi>
                </AppLink>
                <p className="text-sm text-muted">
                  <bdi>{item.company_name}</bdi>
                </p>
              </div>
              {applicationStatus(item) === "veto_window" && item.veto_until ? (
                <span className="text-sm text-muted">
                  <Countdown until={item.veto_until} />
                </span>
              ) : (
                <time dateTime={item.submitted_at ?? item.created_at} className="text-sm text-muted">
                  {f.date(item.submitted_at ?? item.created_at)}
                </time>
              )}
              <Status value={applicationStatus(item)} />
            </li>
          ))}
        </ul>
      </Card>
    </section>
  );
}

export default async function ApplicationsPage({ params, searchParams }: PageProps) {
  await pageLocale(params);
  const sp = await searchParams;
  const me = await withProfile();
  const t = await getTranslations("applications");
  const f = formatter(await getLocale());
  const said = await getTranslations("status");
  const { q, status, offset, suffix } = applicationHistory(sp);
  const client = await api();
  // One cursor spans both lists. Keep outstanding actions first, including any beyond page one.
  const yours = status ? null : await client.GET("/v1/submissions", { params: { query: { group: "yours", q, limit: SIZE, offset } } });
  const waiting = yours ? unwrap(yours) : [];
  const waitingTotal = Number(yours?.response.headers.get("x-total-count") ?? waiting.length);
  const remaining = SIZE - waiting.length;
  // Even a full page of actions needs the count of the second list. The API's smallest limit is one.
  const others = await client.GET("/v1/submissions", {
    params: { query: { group: "rest", q, status, limit: Math.max(1, remaining), offset: Math.max(0, offset - waitingTotal) } },
  });
  const otherRows = unwrap(others);
  const rest = otherRows.slice(0, remaining);
  const total = waitingTotal + Number(others.response.headers.get("x-total-count") ?? otherRows.length);
  const filtered = Boolean(q || status);
  return (
    <>
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel scene="applications" />
      </div>
      <CopilotReview locale={f.locale} context={copilotContext(me.org_id, me.orgs)} />
      {total || filtered || offset ? (
        <>
          <FilterBar search={t("searchLabel")} selects={[{ name: "status", label: t("anyStatus"), options: APPLICATION_STATUSES.map((value) => ({ value, label: said(value) })) }]} />
          <p className="mb-3 text-sm text-muted" role="status">{t("count", { n: f.number(total) })}</p>
        </>
      ) : null}
      {waiting.length || rest.length ? (
        <div className="grid gap-8">
          <List title={t("yours")} items={waiting} suffix={suffix} />
          <List title={t("rest")} items={rest} suffix={suffix} />
          <RestoreRow key={suffix} />
        </div>
      ) : filtered ? (
        <Card>
          <EmptyState art="search" product={BRAND_ID} locale={f.locale} title={t("noHit")} description={t("noHitBody")} />
        </Card>
      ) : (
        <Card>
          <EmptyState
            art="plane"
            product={BRAND_ID}
            locale={f.locale}
            title={t("empty")}
            description={t("emptyBody")}
            actions={
              <Button asChild variant="outline">
                <AppLink href="/approvals"><ClipboardCheck aria-hidden /> {t("toApprovals")}</AppLink>
              </Button>
            }
          />
        </Card>
      )}
      <Pager path="/applications" params={sp} pageSize={SIZE} next={offset + SIZE < total ? String(offset + SIZE) : null} />
    </>
  );
}
