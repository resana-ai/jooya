import { Check, Minus } from "lucide-react";
import { useTranslations } from "next-intl";

export interface MatchFacts {
  title?: boolean;
  matched?: string[];
  missing?: string[];
}

/** Why an opening fits: wanted skills the person has, and those they have not told Jooya about. */
export function Reasons({ match, limit = 99 }: { match: MatchFacts | null | undefined; limit?: number }) {
  const t = useTranslations("opportunities");
  const matched = match?.matched ?? [];
  const missing = match?.missing ?? [];
  if (!match || (!match.title && !matched.length && !missing.length)) return null;
  return (
    <ul aria-label={t("why")} className="flex flex-wrap gap-1.5 text-xs">
      {match.title ? (
        <li className="inline-flex items-center gap-1 rounded-md bg-surface-2 px-2 py-1">
          <Check aria-hidden className="size-3.5" /> {t("titleFits")}
        </li>
      ) : null}
      {matched.slice(0, limit).map((skill) => (
        <li key={skill} className="inline-flex items-center gap-1 rounded-md bg-surface-2 px-2 py-1">
          <Check aria-hidden className="size-3.5" />
          <span className="sr-only">{t("have")}</span>
          <bdi>{skill}</bdi>
        </li>
      ))}
      {missing.slice(0, limit).map((skill) => (
        <li key={skill} className="inline-flex items-center gap-1 rounded-md border border-dashed border-line-strong px-2 py-1 text-muted">
          <Minus aria-hidden className="size-3.5" />
          <span className="sr-only">{t("lack")}</span>
          <bdi>{skill}</bdi>
        </li>
      ))}
    </ul>
  );
}
