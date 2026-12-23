import { useLocale, useTranslations } from "next-intl";
import { formatter } from "@/lib/format";

/** How well an opening fits, as a number with a bar. */
export function Score({ value }: { value: number }) {
  const t = useTranslations("opportunities");
  const f = formatter(useLocale());
  return (
    <div className="grid w-20 shrink-0 gap-1.5 text-center">
      <span className="text-lg font-semibold tabular-nums leading-none">{f.percent(value / 100)}</span>
      <span aria-hidden className="h-1 overflow-hidden rounded-full bg-surface-2">
        <span className="block h-full rounded-full bg-fg" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
      </span>
      <span className="text-xs text-muted">{t("fit")}</span>
    </div>
  );
}
