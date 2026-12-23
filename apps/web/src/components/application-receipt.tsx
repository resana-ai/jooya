import { CopyButton } from "@resana/ui/copy-button";
import { ArrowUpRight, BadgeCheck, CalendarClock, CircleOff, FileCheck2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";

type Receipt = components["schemas"]["SubmissionPackageResponse"];
type Props = Pick<Receipt, "submission" | "employer_updates">;
type Update = NonNullable<Props["employer_updates"]>[number];

/** The receipt is durable. It must never present the initial send as the current hiring stage. */
export function ApplicationReceipt({ submission: s, employer_updates: updates, manage }: Props & { manage?: string }) {
  const t = useTranslations("applications");
  const activity = useTranslations("activity.types");
  const stage = s.external_status;
  const stopped = stage === "consent_revoked" || s.status_reason === "consent_revoked";
  const withdrawn = stage === "withdrawn";
  const interview = stage === "interview";
  const closed = withdrawn || stopped || stage === "rejected";
  const direct = s.channel === "resana_apply";
  const reference = s.external_id || s.id;
  const scheduled = s.next_step;
  const latest = updates?.[0];
  const latestName = latest && activity.has(latest.kind) ? activity(latest.kind as "application_viewed") : null;
  const headline = withdrawn ? t("withdrawn") : stopped ? t("sharingStopped")
    : latestName ?? (stage && activity.has("application_" + stage)
      ? activity(("application_" + stage) as "application_viewed") : t(direct ? "sent" : "sentByYou"));
  const Icon = closed ? CircleOff : interview ? CalendarClock : stage === "hired" ? BadgeCheck : FileCheck2;
  const helper = withdrawn ? t("withdrawnBody") : stopped ? t("sharingStoppedBody")
    : stage === "hired" ? t("hiredHelp") : stage === "rejected" ? t("rejectedHelp")
    : scheduled ? null : interview ? t("interviewHelp") : stage === "offer" ? t("offerHelp")
    : stage ? t("reviewHelp") : direct ? t("sentBody", { employer: s.company_name }) : t("manualHelp");

  return (
    <section aria-label={t("receipt")} className="mb-5 grid min-w-0 gap-4 border-y border-line py-5 xl:grid-cols-[minmax(0,1fr)_auto] xl:items-center xl:gap-8">
      <div className="flex min-w-0 items-start gap-3">
        <Icon className="mt-1 size-5 shrink-0" aria-hidden />
        <div className="min-w-0 space-y-1">
          <h2 className="text-base font-semibold leading-7 sm:text-lg">{headline}</h2>
          {helper ? <p className="max-w-prose text-sm leading-6 text-muted">{helper}</p> : null}
          {manage ? (
            <a className="inline-flex min-h-10 items-center gap-1 text-sm font-medium underline decoration-line underline-offset-4 hover:decoration-current" href={manage}>
              {t("manageInResana")} <ArrowUpRight className="size-4 shrink-0 rtl:-rotate-90" aria-hidden />
            </a>
          ) : null}
        </div>
      </div>
      <div className="min-w-0 rounded-lg bg-surface-2 px-4 pb-3 pt-1">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-2">
          <span className="text-sm text-muted">{t("receipt")}</span>
          <CopyButton text={reference} size="sm" variant="ghost" className="-me-2 min-h-10" label={t("copyReceipt")} />
        </div>
        <bdi className="block max-w-full select-all font-mono text-xs leading-6 wrap-anywhere sm:text-sm" dir="ltr">{reference}</bdi>
      </div>
    </section>
  );
}

export function ReceiptTimeline({ submission: s, employer_updates: updates }: Props) {
  const t = useTranslations("applications");
  const activity = useTranslations("activity.types");
  const f = formatter(useLocale());
  const describe = (change: Update) => activity.has(change.kind) ? activity(change.kind as "application_viewed") : t("employerUpdate");
  const events = [
    ...(updates ?? []).map(change => ({ label: describe(change), at: change.at })),
    { label: t("sentAt"), at: s.submitted_at },
    { label: t("approved"), at: s.approved_at },
    { label: t("prepared"), at: s.created_at },
  ].filter(entry => entry.at);
  return (
    <ol aria-label={t("course")} className="grid min-w-0">
      {events.map(({ label, at }, index) => (
        <li key={index} className="relative flex min-w-0 flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 ps-5 pb-4 last:pb-0">
          {index < events.length - 1 ? <span aria-hidden className="absolute start-[4px] top-3 h-full border-s border-line" /> : null}
          <span aria-hidden className={`absolute start-0 top-[7px] size-[9px] rounded-full border ${index === 0 ? "border-fg bg-fg" : "border-muted bg-surface"}`} />
          <span className={`text-sm leading-6 ${index === 0 ? "font-semibold" : ""}`}>{label}</span>
          <time dateTime={at ?? undefined} className="text-xs leading-5 tabular-nums text-muted">{f.dateTime(at)}</time>
        </li>
      ))}
    </ol>
  );
}
