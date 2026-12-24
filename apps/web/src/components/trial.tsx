"use client";

import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { FlaskConical } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import type { FormAction } from "@/lib/action-result";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";

type Result = components["schemas"]["TrialResponse"];

/** Runs what the form says over last week's openings. Nothing is saved or sent. */
export function Trial({ action, rule = false }: { action: FormAction<Result>; rule?: boolean }) {
  const t = useTranslations("trial");
  const f = formatter(useLocale());
  const [result, setResult] = useState<Result | null>(null);
  const [busy, start] = useTransition();
  const root = useRef<HTMLDivElement>(null);
  const revision = useRef(0);
  useEffect(() => {
    const form = root.current?.closest("form");
    const invalidate = () => {
      revision.current += 1;
      setResult(null);
    };
    const events = ["input", "change", "reset"];
    for (const event of events) form?.addEventListener(event, invalidate);
    return () => {
      revision.current += 1;
      for (const event of events) form?.removeEventListener(event, invalidate);
    };
  }, []);
  const list = (items: Result["kept"], count: number, title: string) =>
    count ? (
      <div>
        <h4 className="mb-1.5 font-medium">{title}</h4>
        <ul className="grid gap-1.5">
          {items.map((item, index) => (
            <li key={index} className="flex flex-wrap justify-between gap-x-3">
              <span>
                <bdi>{item.title}</bdi>
                <span className="text-muted"> · {f.list([item.company_name, item.city])}</span>
              </span>
              <span className="text-muted">{item.match_score == null ? t(item.salary_floor || item.salary_max ? "pay" : "noPay", { amount: f.money(item.salary_max ?? item.salary_floor) }) : f.percent(item.match_score / 100)}</span>
            </li>
          ))}
          {count > items.length ? <li className="text-muted">{t("more", { n: count - items.length })}</li> : null}
        </ul>
      </div>
    ) : null;
  return (
    <div ref={root} className="grid gap-3 sm:col-span-2">
      <Button
        type="button"
        variant="outline"
        loading={busy}
        className="justify-self-start"
        onClick={(event) => {
          const form = event.currentTarget.form;
          if (!form?.reportValidity()) return;
          const data = new FormData(form);
          const attempt = ++revision.current;
          setResult(null);
          start(async () => {
            const answer = await action(data);
            if (attempt !== revision.current) return;
            if (answer.ok) setResult(answer.data ?? null);
            else toast({ title: answer.error.title, description: answer.error.detail ?? undefined, tone: "danger" });
          });
        }}
      >
        <FlaskConical aria-hidden /> {t("run")}
      </Button>
      <div role="status">
        {result ? (
          <div className="grid gap-3 rounded-control bg-surface-2 p-4 text-sm">
            <p>{result.looked ? t(rule ? "ruleResult" : "searchResult", { looked: result.looked, kept: result.kept_count, out: result.left_out_count }) : t("nothing")}</p>
            {rule ? list(result.left_out ?? [], result.left_out_count, t("leftOut")) : null}
            {list(result.kept ?? [], result.kept_count, t("kept"))}
            <p className="text-muted">{t("nothingSaved")}</p>
          </div>
        ) : null}
      </div>
    </div>
  );
}
