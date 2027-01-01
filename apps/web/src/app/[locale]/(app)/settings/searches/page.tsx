import { Plus, Search, Trash2 } from "lucide-react";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { HuntButton } from "@/components/hunt-button";
import { Disclosure, Section } from "@/components/parts";
import { SearchEditor } from "@/components/search-editor";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { removeSearch } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";
import { WEEK } from "@/lib/view";

export const generateMetadata = titled("mySearches");

export default async function MySearchesPage({ params }: PageProps) {
  await pageLocale(params);
  const me = await withProfile();
  const t = await getTranslations("mySearches");
  const criteria = await getTranslations("criteria");
  const f = formatter(await getLocale());
  const searches = unwrap(await (await api()).GET("/v1/searches"));
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          <AppLink href="/opportunities/searches" className="text-sm underline underline-offset-4">
            {t("history")}
          </AppLink>
        }
      />
      <div className="grid gap-5">
        {searches.map((search) => {
          const name = search.name ?? t(search.is_main ? "main" : "unnamed");
          const when = search.days?.length === 7 ? t("everyDay") : f.list(WEEK.filter((day) => search.days?.includes(day)).map((day) => t(`weekdays.${day}`)));
          return (
            <Section
              key={search.id}
              icon={<Search aria-hidden />}
              title={<bdi>{name}</bdi>}
              description={
                <>
                  <bdi>{f.list(search.target_roles)}</bdi>
                  <span className="block">
                    {search.is_active && search.days?.length ? t("when", { days: when, hour: f.digits(`${search.hour}:00`) }) : t("off")}
                    {" · "}
                    {f.list([search.cities?.length ? f.list(search.cities) : null, criteria(`modes.${search.remote_preference}` as "modes.any"), search.min_salary != null ? t("from", { amount: f.money(search.min_salary) }) : null, search.daily_limit ? t("atMost", { n: search.daily_limit }) : null])}
                  </span>
                </>
              }
              actions={
                <div className="flex flex-wrap gap-2">
                  <HuntButton variant="outline" search={search.id} disabled={me.status === "paused"} />
                  {search.is_main ? null : (
                    <ActionButton action={removeSearch} fields={{ id: search.id }} variant="ghost" aria-label={t("remove", { name })} confirm={{ title: t("removeTitle"), description: t("removeBody"), label: t("removeLabel"), tone: "danger" }}>
                      <Trash2 aria-hidden /> {t("removeLabel")}
                    </ActionButton>
                  )}
                </div>
              }
            >
              <Disclosure title={t("change")}>
                <SearchEditor search={search} />
              </Disclosure>
            </Section>
          );
        })}
        <Section icon={<Plus aria-hidden />} title={t("new")} description={t("newBody")}>
          <SearchEditor />
        </Section>
        <p className="text-sm text-muted">{t("sources")}</p>
      </div>
    </>
  );
}
