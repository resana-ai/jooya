import { CalendarDays } from "lucide-react";
import { Card } from "@resana/ui/card";
import { Funnel } from "@resana/ui/chart";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { ProductFigure } from "@/components/product-figure";
import { Section } from "@/components/parts";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("reports");

const STEPS = ["postings_reviewed", "opportunities_found", "applications_submitted", "replies_received", "interviews_scheduled"] as const;

interface Weekly {
  funnel?: Partial<Record<(typeof STEPS)[number], number>>;
  insights_fa?: string[];
  insights_en?: string[];
}

export default async function ReportsPage({ params }: PageProps) {
  await pageLocale(params);
  await withProfile();
  const t = await getTranslations("reports");
  const f = formatter(await getLocale());
  const reports = unwrap(await (await api()).GET("/v1/reports/weekly", { params: { query: { limit: 12 } } }));
  return (
    <>
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel scene="reports" />
      </div>
      {reports.length ? (
        <div className="grid gap-5">
          {reports.map((item) => {
            const report = item.report as Weekly;
            const notes = (f.locale === "fa" ? report.insights_fa : report.insights_en) ?? [];
            return (
              <Section key={item.id} icon={<CalendarDays aria-hidden />} title={t("week", { date: f.date(item.week_end) })}>
                <Funnel caption={t("title")} stages={STEPS.map((key) => ({ label: t(`steps.${key}`), value: report.funnel?.[key] ?? 0, display: f.number(report.funnel?.[key] ?? 0) }))} />
                {notes.length ? (
                  <ul className="grid list-disc gap-1 ps-5 text-sm text-muted">
                    {notes.map((note) => (
                      <li key={note}>{f.digits(note)}</li>
                    ))}
                  </ul>
                ) : null}
              </Section>
            );
          })}
        </div>
      ) : (
        <Card>
          <EmptyState art="chart" product={BRAND_ID} locale={f.locale} title={t("empty")} description={t("emptyBody")} />
        </Card>
      )}
    </>
  );
}
