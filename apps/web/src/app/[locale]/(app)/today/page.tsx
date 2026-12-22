import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { Stat } from "@resana/ui/stat";
import { ArrowLeft, Briefcase, CalendarCheck2, ClipboardCheck, History, Hourglass, Moon, Send } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { Activity } from "@/components/activity";
import { Adviser } from "@/components/adviser";
import { AppLink } from "@/components/app-link";
import { CompanyMark } from "@/components/company-mark";
import { CopilotReview } from "@/components/copilot-review";
import { HuntButton } from "@/components/hunt-button";
import { HuntRun } from "@/components/hunt-steps";
import { Countdown } from "@/components/live";
import { Section } from "@/components/parts";
import { ProductFigure } from "@/components/product-figure";
import { Score } from "@/components/score";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { copilotContext } from "@/lib/copilot";
import { formatter } from "@/lib/format";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("today");

export default async function TodayPage({ params }: PageProps) {
  await pageLocale(params);
  const me = await withProfile();
  const t = await getTranslations("today");
  const f = formatter(await getLocale());
  const client = await api();
  const [cards, actions, fresh, hunts, activity, expired] = await Promise.all([
    client.GET("/v1/approvals/pending").then(unwrap),
    client.GET("/v1/submissions", { params: { query: { group: "yours", limit: 5 } } }),
    client.GET("/v1/opportunities", { params: { query: { status: "discovered", limit: 4 } } }).then(unwrap),
    client.GET("/v1/opportunities/hunts", { params: { query: { limit: 3 } } }).then(unwrap),
    client.GET("/v1/activity", { params: { query: { limit: 8 } } }).then(unwrap),
    client.GET("/v1/submissions", { params: { query: { status: "elapsed", limit: 1 } } }),
  ]);
  const elapsed = unwrap(expired);
  const elapsedCount = Number(expired.response.headers.get("x-total-count") ?? elapsed.length);
  const open = unwrap(actions);
  const openCount = Number(actions.response.headers.get("x-total-count") ?? open.length);
  const waiting = cards.length + openCount;
  return (
    <>
      <div className="workspace-intro">
        <PageHeader
          title={me.name ? <span className="wrap-anywhere">{t("hello", { name: me.name })}</span> : t("title")}
          description={waiting ? t("waitingCount", { n: waiting }) : t("nothingWaiting")}
          actions={<HuntButton disabled={me.status === "paused"} />}
        />
        <ProductFigure panel scene="today" />
      </div>
      <CopilotReview locale={f.locale} context={copilotContext(me.org_id, me.orgs)} />
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <Stat icon={<Hourglass aria-hidden />} label={t("waiting")} value={f.number(waiting)} />
        <Stat icon={<Send aria-hidden />} label={t("sentToday")} value={f.number(me.sent_today)} hint={t("ofLimit", { n: me.daily_cap })} />
        <Stat icon={<CalendarCheck2 aria-hidden />} label={t("sentMonth")} value={f.number(me.sent_this_month)} hint={t("ofLimit", { n: me.monthly_limit })} />
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="grid gap-5">
          <Section
            icon={<ClipboardCheck aria-hidden />}
            title={t("waiting")}
            actions={openCount > open.length ? (
              <Button asChild variant="ghost" size="sm">
                <AppLink href="/applications">{t("allApplications")}<ArrowLeft aria-hidden className="ltr:rotate-180" /></AppLink>
              </Button>
            ) : null}
          >
            {waiting ? (
              <ul className="-mx-2 divide-y divide-line">
                {cards.map((card) => (
                  <li key={card.id} className="relative flex flex-wrap items-center gap-3 rounded-control px-2 py-3 hover:bg-surface-2/60">
                    <CompanyMark name={card.company_name} />
                    <div className="min-w-0 flex-1 basis-40">
                      <AppLink href={`/approvals/${card.id}`} className="font-medium after:absolute after:inset-0">
                        <bdi>{card.job_title}</bdi>
                      </AppLink>
                      <p className="text-sm text-muted">
                        <bdi>{card.company_name}</bdi>
                      </p>
                    </div>
                    <span className="text-sm text-muted">{t(card.kind === "followup" ? "readFollowup" : "readLetter")}</span>
                  </li>
                ))}
                {open.map((item) => (
                  <li key={item.id} className="relative flex flex-wrap items-center gap-3 rounded-control px-2 py-3 hover:bg-surface-2/60">
                    <div className="min-w-0 flex-1 basis-52">
                      <AppLink href={`/applications/${item.id}`} className="font-medium after:absolute after:inset-0">
                        <bdi>{item.job_title}</bdi>
                      </AppLink>
                      <p className="text-sm text-muted">
                        <bdi>{item.company_name}</bdi>
                      </p>
                    </div>
                    {item.status === "veto_window" && item.veto_until ? (
                      <span className="text-sm text-muted">
                        <Countdown until={item.veto_until} />
                      </span>
                    ) : (
                      <Status value={item.status} />
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("nothingBody")}</p>
            )}
          </Section>
          {elapsedCount ? (
            <Section icon={<Hourglass aria-hidden />} title={t("elapsed", { n: elapsedCount })}>
              <p className="text-sm text-muted">{t("elapsedBody")}</p>
              <AppLink className="underline underline-offset-4" href="/applications?status=elapsed">{t("reviewElapsed")}</AppLink>
            </Section>
          ) : null}
          <Section
            icon={<Briefcase aria-hidden />}
            title={t("fresh")}
            actions={
              <div className="flex flex-wrap gap-1">
                <Button asChild variant="ghost" size="sm">
                  <AppLink href="/opportunities/overnight"><Moon aria-hidden /> {t("overnight")}</AppLink>
                </Button>
                <Button asChild variant="ghost" size="sm">
                  <AppLink href="/opportunities">
                    {t("all")}
                    <ArrowLeft aria-hidden className="ltr:rotate-180" />
                  </AppLink>
                </Button>
              </div>
            }
          >
            {fresh.length ? (
              <ul className="-mx-2 divide-y divide-line">
                {fresh.map((item) => (
                  <li key={item.id} className="relative flex items-center gap-4 rounded-control px-2 py-3 hover:bg-surface-2/60">
                    <CompanyMark name={item.company_name} />
                    <div className="min-w-0 flex-1">
                      <AppLink href={`/opportunities/${item.id}`} className="font-medium after:absolute after:inset-0">
                        <bdi>{item.title}</bdi>
                      </AppLink>
                      <p className="text-sm text-muted">{f.list([item.company_name, item.city])}</p>
                    </div>
                    <Score value={item.match_score} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{hunts.length ? t("noFresh") : t("noHunt")}</p>
            )}
          </Section>
        </div>
        <div className="grid gap-5">
          <Suspense fallback={null}>
            <Adviser />
          </Suspense>
          <Section
            icon={<History aria-hidden />}
            title={t("hunts")}
            actions={
              hunts.length ? (
                <Button asChild variant="ghost" size="sm">
                  <AppLink href="/opportunities/searches">
                    {t("allHunts")}
                    <ArrowLeft aria-hidden className="ltr:rotate-180" />
                  </AppLink>
                </Button>
              ) : null
            }
          >
            {hunts.length ? (
              <ul className="grid gap-4">
                {hunts.map((run) => (
                  <li key={run.id}>
                    <HuntRun run={run} link />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("noHunt")}</p>
            )}
          </Section>
          <Card className="p-5 sm:p-6">
            <SectionTitle className="mb-4 font-semibold">{t("activity")}</SectionTitle>
            {activity.length ? <Activity items={activity} /> : <p className="text-sm text-muted">{t("noActivity")}</p>}
          </Card>
        </div>
      </div>
    </>
  );
}
