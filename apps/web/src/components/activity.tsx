import { Timeline } from "@resana/ui/timeline";
import { Bot, Building2, UserRound } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";
import { decideSeveral } from "@/lib/mutations";
import { productName } from "@/lib/products";
import { RestoreSelection } from "./several";

const words = (value: unknown) => (typeof value === "string" && value ? value : undefined);

/** What Jooya did and what the person did, newest first. */
export function Activity({ items }: { items: components["schemas"]["ActivityResponse"][] }) {
  const t = useTranslations("activity");
  const f = formatter(useLocale());
  return (
    <Timeline
      items={items.map((item) => ({
        id: item.id,
        icon: item.actor === "user" ? <UserRound aria-hidden /> : item.actor === "employer" ? <Building2 aria-hidden /> : <Bot aria-hidden />,
        title: t.has(`types.${item.action_type}`) ? t(`types.${item.action_type}` as "types.package_prepared") : t("other"),
        description: (
          <>
            <span className="sr-only">{t(item.actor === "user" ? "you" : item.actor === "employer" ? "employer" : "jooya")} </span>
            <bdi>{f.list([words(item.details.opportunity_title), words(item.details.company_name)])}</bdi>
            {item.action_type.startsWith("openings_") && typeof item.details.count === "number" ? (
              <span className="block">{t("openingsCount", { n: item.details.count })}</span>
            ) : null}
            {item.can_undo ? <RestoreSelection receipt={item.id} action={decideSeveral} /> : null}
            {item.details.source ? <span className="block">{t("from", { product: productName(item.details.source, f.locale) })}</span> : null}
          </>
        ),
        time: f.dateTime(item.created_at),
        datetime: item.created_at,
      }))}
    />
  );
}
