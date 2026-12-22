import { Search } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { ProductFigure } from "@/components/product-figure";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("approvals");

export default async function ApprovalsPage({ params }: PageProps) {
  await pageLocale(params);
  await withProfile();
  const t = await getTranslations("approvals");
  const f = formatter(await getLocale());
  const cards = unwrap(await (await api()).GET("/v1/approvals/pending"));
  return (
    <>
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel scene="approvals" />
      </div>
      {cards.length ? (
        <ul className="grid gap-4 lg:grid-cols-2">
          {cards.map((card) => (
            <li key={card.id}>
              <Card className="relative grid h-full content-start gap-3 p-5 hover:bg-surface-2/60 sm:p-6">
                <div>
                  <AppLink href={`/approvals/${card.id}`} className="font-semibold after:absolute after:inset-0">
                    <bdi>{card.job_title}</bdi>
                  </AppLink>
                  <p className="text-sm text-muted">{f.list([card.company_name, t(card.kind === "followup" ? "followup" : "application")])}</p>
                </div>
                <p dir="auto" className="line-clamp-3 text-sm leading-7">
                  {card.edited_payload ?? card.package?.cover_letter}
                </p>
                <p className="flex flex-wrap justify-between gap-2 text-sm text-muted">
                  <span>{t(card.channel === "resana_apply" ? "viaResana" : "viaYou")}</span>
                  <time dateTime={card.created_at}>{f.dateTime(card.created_at)}</time>
                </p>
              </Card>
            </li>
          ))}
        </ul>
      ) : (
        <Card>
          <EmptyState
            art="inbox"
            product={BRAND_ID}
            locale={f.locale}
            title={t("empty")}
            description={t("emptyBody")}
            actions={
              <Button asChild variant="outline">
                <AppLink href="/opportunities"><Search aria-hidden /> {t("toOpenings")}</AppLink>
              </Button>
            }
          />
        </Card>
      )}
    </>
  );
}
