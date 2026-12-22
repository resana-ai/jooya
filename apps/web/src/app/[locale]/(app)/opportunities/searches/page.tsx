import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { HuntButton } from "@/components/hunt-button";
import { HuntRun } from "@/components/hunt-steps";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("searches");

export default async function SearchesPage({ params }: PageProps) {
  await pageLocale(params);
  const me = await withProfile();
  const t = await getTranslations("searches");
  const nav = await getTranslations("opportunities");
  const locale = (await getLocale()) === "en" ? "en" : "fa";
  const runs = unwrap(await (await api()).GET("/v1/opportunities/hunts", { params: { query: { limit: 30 } } }));
  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: nav("title"), href: "/opportunities" }, { label: t("title") }]}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
        title={t("title")}
        description={t("description")}
        actions={<HuntButton disabled={me.status === "paused"} />}
      />
      <Card>
        {runs.length ? (
          <ul className="divide-y divide-line">
            {runs.map((run, index) => (
              <li key={run.id} className="p-5 sm:px-6">
                <HuntRun run={run} open={index === 0} link />
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState art="search" product={BRAND_ID} locale={locale} title={t("empty")} description={t("emptyBody")} />
        )}
      </Card>
    </>
  );
}
