import { Minus, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import type { components } from "@/lib/api/schema";

type Reason = components["schemas"]["Evidence"];

/** Reasons for and against an opening, each with the posting's own words. */
export function EvidenceList({ items }: { items: readonly Reason[] | undefined }) {
  const t = useTranslations("evidence");
  const label = (reason: Reason) => (t.has(`about.${reason.about}`) ? t(`about.${reason.about}` as "about.skill", { name: reason.name ?? "" }) : null);
  if (!items?.length) return <p className="text-sm text-muted">{t("none")}</p>;
  return (
    <div className="grid gap-4 text-sm sm:grid-cols-2">
      {(["for", "against"] as const).map((side) => {
        const reasons = items.filter((item) => item.side === side);
        const Icon = side === "for" ? Plus : Minus;
        return reasons.length ? (
          <div key={side} className="min-w-0">
            <h3 className="mb-2 flex items-center gap-1.5 font-medium">
              <Icon aria-hidden className="size-4" /> {t(side)}
            </h3>
            <ul className="grid gap-2.5">
              {reasons.map((reason, index) => (
                <li key={index} className="border-s border-line-strong ps-3">
                  {label(reason) ? <p>{label(reason)}</p> : null}
                  {reason.quote ? (
                    <q dir="auto" className="block break-words text-muted">
                      {reason.quote}
                    </q>
                  ) : null}
                  {reason.by === "model" ? <p className="mt-0.5 text-xs text-muted">{t("byModel")}</p> : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null;
      })}
    </div>
  );
}
