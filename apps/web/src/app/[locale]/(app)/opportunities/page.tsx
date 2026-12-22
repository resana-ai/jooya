import { Banknote, Building2, History, House, MapPin, Moon, Target } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { CompanyMark } from "@/components/company-mark";
import { Fact } from "@/components/fact";
import { AreaField } from "@/components/form-field";
import { FilterBar } from "@/components/filter-bar";
import { HuntButton } from "@/components/hunt-button";
import { Pager, param } from "@/components/pager";
import { Disclosure } from "@/components/parts";
import { SeveralBar, SeveralGroup, Tick } from "@/components/several";
import { ProductFigure } from "@/components/product-figure";
import { Reasons } from "@/components/reasons";
import { Score } from "@/components/score";
import { Status } from "@/components/status";
import { ViewTabs } from "@/components/view-tabs";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { decideSeveral, scorePosting } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";
import { offsetOf } from "@/lib/view";

export const generateMetadata = titled("opportunities");

const VIEWS = ["discovered", "saved", "preparing", "submitted", "dismissed"] as const;
const SIZE = 20;
const MODES = ["remote", "hybrid", "on_site"] as const;
const FITS = ["60", "70", "80", "90"] as const;
const PAYS = ["300000000", "500000000", "700000000", "1000000000"] as const; // rials a month
const SORTS = ["fit", "newest", "pay"] as const;

export default async function OpportunitiesPage({ params, searchParams }: PageProps) {
  await pageLocale(params);
  const sp = await searchParams;
  const me = await withProfile();
  const t = await getTranslations("opportunities");
  const status = await getTranslations("status");
  const f = formatter(await getLocale());
  const view = VIEWS.find((value) => value === param(sp, "status")) ?? "discovered";
  const offset = offsetOf(param(sp, "cursor"));
  const asked = {
    q: param(sp, "q")?.slice(0, 120),
    mode: MODES.find((value) => value === param(sp, "mode")),
    min_score: Number(FITS.find((value) => value === param(sp, "fit"))) || undefined,
    pay_from: Number(PAYS.find((value) => value === param(sp, "pay"))) || undefined,
  };
  const sort = SORTS.find((value) => value === param(sp, "sort"));
  const answer = await (await api()).GET("/v1/opportunities", { params: { query: { ...asked, sort, status: view, limit: SIZE, offset } } });
  const items = unwrap(answer);
  const openingIds = items.map((item) => item.id);
  const total = Number(answer.response.headers.get("x-total-count") ?? items.length);
  const filtered = Object.values(asked).some((value) => value !== undefined);
  const lastSearch = !total && !offset && !filtered && view === "discovered"
    ? (await (await api()).GET("/v1/opportunities/hunts", { params: { query: { limit: 1 } } })).data?.[0]
    : undefined;
  const below = lastSearch?.opportunities_found === 0
    ? lastSearch.steps?.find((step) => step.kind === "skipped" && step.rule === "score" && step.count > 0 && step.limit != null)
    : undefined;
  const to = (value: string) => {
    const query = new URLSearchParams(Object.entries(sp).flatMap(([key, v]) => (typeof v === "string" && key !== "cursor" && key !== "status" ? [[key, v]] : [])));
    if (value !== "discovered") query.set("status", value);
    return query.size ? `/opportunities?${query}` : "/opportunities";
  };
  const severalView = view === "preparing" || view === "submitted" ? null : view;
  const paused = me.status === "paused";
  return (
    <>
      <div className="workspace-intro">
        <PageHeader
          title={t("title")}
          description={t("description")}
          actions={
            <>
              <HuntButton disabled={paused} />
              <Button asChild variant="outline">
                <AppLink href="/opportunities/overnight"><Moon aria-hidden /> {t("overnight")}</AppLink>
              </Button>
              <Button asChild variant="ghost">
                <AppLink href="/opportunities/searches"><History aria-hidden /> {t("history")}</AppLink>
              </Button>
            </>
          }
        />
        <ProductFigure panel scene="opportunities" />
      </div>
      <div className="mb-5">
        <Disclosure title={t("elsewhere")} description={t("elsewhereBody")}>
          <ActionForm action={scorePosting} className="grid gap-4">
            <AreaField name="posting" label={t("posting")} hint={t("postingHint")} rows={5} required minLength={12} maxLength={20_000} dir="auto" />
            <SubmitButton className="justify-self-start" variant="outline">
              <Target aria-hidden /> {t("scoreIt")}
            </SubmitButton>
          </ActionForm>
        </Disclosure>
      </div>
      <ViewTabs
        label={t("title")}
        current={view}
        items={VIEWS.map((value) => ({ value, label: status(value), href: to(value) }))}
      />
      <FilterBar
        search={t("searchLabel")}
        selects={[
          { name: "mode", label: t("anyMode"), options: MODES.map((value) => ({ value, label: t(`modes.${value}`) })) },
          { name: "fit", label: t("anyFit"), options: FITS.map((value) => ({ value, label: t("fitFrom", { n: f.percent(Number(value) / 100) }) })) },
          { name: "pay", label: t("anyPay"), options: PAYS.map((value) => ({ value, label: t("payFrom", { amount: f.money(Number(value)) }) })) },
          { name: "sort", label: t("sort.fit"), options: SORTS.slice(1).map((value) => ({ value, label: t(`sort.${value}`) })) },
        ]}
      />
      <p className="mb-3 text-sm text-muted" role="status">{t("count", { n: f.number(total) })}</p>
      <SeveralGroup key={`${view}-${offset}-${openingIds.join(",")}`} ids={openingIds}>
        {items.length && severalView ? <SeveralBar key={view} view={severalView} action={decideSeveral} /> : null}
        {items.length ? (
          <Card>
            <ul className="divide-y divide-line">
              {items.map((item) => (
                <li key={item.id} className="relative flex items-start gap-3 p-4 hover:bg-surface-2/60 sm:gap-5 sm:px-6">
                  {severalView ? <Tick id={item.id} title={item.title} /> : null}
                  <CompanyMark name={item.company_name} />
                  <div className="grid min-w-0 flex-1 gap-2">
                    <div>
                      <AppLink href={`/opportunities/${item.id}`} className="font-medium after:absolute after:inset-0">
                        <bdi>{item.title}</bdi>
                      </AppLink>
                      <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
                        <Fact icon={Building2}><bdi>{item.company_name || t("unnamed")}</bdi></Fact>
                        {item.city ? <Fact icon={MapPin}><bdi>{item.city}</bdi></Fact> : null}
                        {t.has(`modes.${item.remote_type}`) ? <Fact icon={House}>{t(`modes.${item.remote_type}` as "modes.remote")}</Fact> : null}
                        {item.salary_floor ? <Fact icon={Banknote}>{t("from", { amount: f.money(item.salary_floor) })}</Fact> : null}
                      </p>
                    </div>
                    <Reasons match={item.match} limit={4} />
                  </div>
                  <div className="grid justify-items-center gap-2">
                    <Score value={item.match_score} />
                    {view === "discovered" ? null : <Status value={item.status} />}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        ) : (
          <Card>
            <EmptyState
              art="search"
              product={BRAND_ID}
              locale={f.locale}
              title={t(filtered ? "noHit" : below ? "belowFit" : view === "discovered" ? "empty" : "emptyView")}
              description={filtered ? t("noHitBody") : below && lastSearch ? t("belowFitDetail", {
                found: lastSearch.postings_evaluated, count: below.count, percent: below.limit ?? 0,
                when: f.dateTime(lastSearch.created_at),
              }) : view === "discovered" ? t("emptyBody") : undefined}
              actions={filtered ? (
                <Button asChild variant="outline"><AppLink href={`/opportunities?status=${view}`}>{t("clearFilters")}</AppLink></Button>
              ) : below ? (
                <Button asChild variant="outline"><AppLink href={lastSearch?.search_name ? "/settings/searches" : "/settings"}>{t("editFit")}</AppLink></Button>
              ) : view === "discovered" ? <HuntButton variant="outline" disabled={paused} /> : null}
            />
          </Card>
        )}
      </SeveralGroup>
      <Pager path="/opportunities" params={sp} pageSize={SIZE} next={offset + SIZE < total ? String(offset + SIZE) : null} />
    </>
  );
}
