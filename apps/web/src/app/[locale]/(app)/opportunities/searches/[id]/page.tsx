import { Briefcase, Gauge, ListChecks, LoaderCircle, OctagonX, Undo2 } from "lucide-react";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { HuntRun } from "@/components/hunt-steps";
import { Refresh } from "@/components/live";
import { Facts, Section } from "@/components/parts";
import { Score } from "@/components/score";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { stopRun, undoRun } from "@/lib/mutations";
import { pageLocale, recordId, type RecordProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("run");

export default async function RunPage({ params }: RecordProps) {
  await pageLocale(params);
  const id = await recordId(params);
  await withProfile();
  const t = await getTranslations("run");
  const history = await getTranslations("searches");
  const f = formatter(await getLocale());
  const run = unwrap(await (await api()).GET("/v1/opportunities/hunts/{run_id}", { params: { path: { run_id: id } } }));
  const openings = run.openings ?? [];
  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: history("title"), href: "/opportunities/searches" }, { label: f.dateTime(run.created_at) }]}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
        title={run.search_name ?? t("title")}
        description={f.dateTime(run.created_at)}
      />
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="grid gap-5 lg:order-2">
          <Section icon={<Gauge aria-hidden />} title={t("cost")}>
            <Facts
              items={[
                [t("took"), t("seconds", { n: Math.max(1, Math.round(run.duration_ms / 1000)) })],
                [t("model"), run.model_calls ? t("calls", { n: run.model_calls }) : t("noModel")],
                ...(run.model_tokens ? ([[t("tokens"), f.number(run.model_tokens)]] as [string, string][]) : []),
              ]}
            />
          </Section>
          {run.status === "working" ? (
            <Section icon={<LoaderCircle aria-hidden />} title={t("working")} description={t("workingBody")}>
              <Refresh />
              <ActionButton action={stopRun} fields={{ id }} variant="danger" success={t("stopped")}>
                <OctagonX aria-hidden /> {t("stop")}
              </ActionButton>
            </Section>
          ) : (
            <Section icon={<Undo2 aria-hidden />} title={t("undo")} description={t(run.status === "undone" ? "undone" : run.can_undo ? "undoBody" : "noUndo")}>
              {run.can_undo ? (
                <ActionButton action={undoRun} fields={{ id }} variant="outline" success={t("undone")} confirm={{ title: t("undoTitle"), description: t("undoBody"), label: t("undoLabel"), tone: "danger" }}>
                  <Undo2 aria-hidden /> {t("undoLabel")}
                </ActionButton>
              ) : null}
            </Section>
          )}
        </div>
        <div className="grid gap-5">
          <Section icon={<ListChecks aria-hidden />} title={t("steps")}>
            <HuntRun run={run} open />
          </Section>
          <Section icon={<Briefcase aria-hidden />} title={t("found")}>
            {openings.length ? (
              <ul className="divide-y divide-line">
                {openings.map((item) => (
                  <li key={item.id} className="relative flex items-center gap-4 py-3 first:pt-0 last:pb-0">
                    <div className="min-w-0 flex-1">
                      <AppLink href={`/opportunities/${item.id}`} className="font-medium after:absolute after:inset-0">
                        <bdi>{item.title}</bdi>
                      </AppLink>
                      <p className="text-sm text-muted">
                        <bdi>{item.company_name}</bdi>
                      </p>
                    </div>
                    <Status value={item.status} />
                    <Score value={item.match_score} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("foundNothing")}</p>
            )}
          </Section>
        </div>
      </div>
    </>
  );
}
