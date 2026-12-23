import { Badge, type BadgeTone } from "@resana/ui/badge";
import { useTranslations } from "next-intl";

const TONES: Record<string, BadgeTone> = {
  discovered: "product",
  preparing: "warning",
  draft: "warning",
  queued: "info",
  veto_window: "warning",
  awaiting_user: "warning",
  submitted: "product",
  interview: "product",
  failed: "danger",
};

/** A status as a badge with its Persian or English label; waiting is a warning, an ending is neutral. */
export function Status({ value }: { value: string }) {
  const t = useTranslations("status");
  return (
    <Badge tone={TONES[value] ?? "neutral"} dot>
      {t.has(value) ? t(value) : t("other")}
    </Badge>
  );
}
