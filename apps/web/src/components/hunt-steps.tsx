import { toLatinDigits } from "@resana/ui/format";
import { ChevronDown } from "lucide-react";
import { AppLink } from "./app-link";
import { useLocale, useTranslations } from "next-intl";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";
import { huntStep } from "@/lib/view";

/** The value of a rule as people read it: money in toman, the way of working by name. */
export function ruleValue(rule: string | null | undefined, value: string | null | undefined, money: (rials: number) => string, mode: (name: string) => string): string {
  if (!value) return "";
  if (rule?.endsWith("pay_below")) return money(Number(toLatinDigits(value)));
  return rule?.endsWith("mode") && ["remote", "hybrid", "on_site"].includes(value) ? mode(value) : value;
}

type Run = components["schemas"]["HuntRunResponse"];

/** One search: when, what came of it and, on request, every step with its source. */
export function HuntRun({ run, open = false, link = false }: { run: Run; open?: boolean; link?: boolean }) {
  const t = useTranslations("today");
  const modes = useTranslations("opportunities");
  const f = formatter(useLocale());
  const steps = run.steps ?? [];
  return (
    <div className="grid gap-1 text-sm">
      <p className="flex flex-wrap justify-between gap-x-3">
        <span className="font-medium">
          {run.search_name ? <bdi>{run.search_name} · </bdi> : null}
          {t(run.run_type === "scheduled_daily" ? "daily" : "onDemand")}
        </span>
        <time dateTime={run.created_at} className="text-muted">
          {f.dateTime(run.created_at)}
        </time>
      </p>
      <p className="text-muted">
        {run.status === "failed" ? t("huntFailed") : run.status === "undone" ? t("huntUndone") : run.status === "working" ? t("huntWorking") : t("huntResult", { looked: run.postings_evaluated, found: run.opportunities_found, blocked: run.blocked_filtered })}
      </p>
      {steps.length ? (
        <details className="group" open={open}>
          <summary className="inline-flex min-h-8 cursor-pointer list-none items-center gap-1.5 font-medium underline-offset-4 hover:underline [&::-webkit-details-marker]:hidden">
            {t("steps")}
            <ChevronDown aria-hidden className="size-4 text-muted transition-transform group-open:rotate-180" />
          </summary>
          <ol className="mt-1 grid gap-2 border-s border-line ps-4">
            {steps.map((step, index) => (
              <li key={index}>
                {t.rich(`did.${huntStep(step)}`, {
                  q: (text) => <bdi>{text}</bdi>,
                  n: step.count,
                  query: ruleValue(step.rule, step.query, f.money, (mode) => modes(`modes.${mode}` as "modes.remote")),
                  limit: step.rule === "pay" ? f.money(step.limit) : step.rule === "limit" || step.rule === "age" ? f.number(step.limit ?? 0) : f.percent((step.limit ?? 0) / 100),
                })}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
      {link ? (
        <AppLink href={`/opportunities/searches/${run.id}`} className="justify-self-start underline underline-offset-4">
          {t("runDetails")}
          <span className="sr-only"> {f.dateTime(run.created_at)}</span>
        </AppLink>
      ) : null}
    </div>
  );
}
