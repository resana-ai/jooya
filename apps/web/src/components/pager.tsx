import { Button } from "@resana/ui/button";
import { ChevronLeft, ChevronRight, ChevronsRight } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { offsetOf } from "@/lib/view";
import { AppLink } from "./app-link";

/** Cursor pagination as plain links: `?cursor=` is added to the current filters. */
export async function Pager({
  path,
  params,
  next,
  pageSize,
}: {
  path: string;
  params: Record<string, string | string[] | undefined>;
  next?: string | null;
  pageSize: number;
}) {
  const t = await getTranslations("common");
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (key === "cursor" || value === undefined) continue;
    for (const v of Array.isArray(value) ? value : [value]) query.append(key, v);
  }
  const offset = offsetOf(param(params, "cursor"));
  if (!next && !offset) return null;
  const link = (cursor: number) => {
    const target = new URLSearchParams(query);
    if (cursor > 0) target.set("cursor", String(cursor));
    return target.size ? `${path}?${target}` : path;
  };
  return (
    <nav aria-label={t("pages")} className="flex flex-wrap items-center gap-2 py-4">
      {offset > pageSize ? (
        <Button asChild variant="ghost" size="sm">
          <AppLink href={link(0)}><ChevronsRight aria-hidden className="ltr:rotate-180" /> {t("firstPage")}</AppLink>
        </Button>
      ) : null}
      {offset > 0 ? (
        <Button asChild variant="outline" size="sm">
          <AppLink href={link(offset - pageSize)} rel="prev"><ChevronRight aria-hidden className="ltr:rotate-180" /> {t("previousPage")}</AppLink>
        </Button>
      ) : null}
      {next ? (
        <Button asChild variant="outline" size="sm" className="ms-auto">
          <AppLink href={link(Number(next))} rel="next">
            {t("nextPage")}
            <ChevronLeft aria-hidden className="ltr:rotate-180" />
          </AppLink>
        </Button>
      ) : null}
    </nav>
  );
}

/** First value of a search param. */
export function param(params: Record<string, string | string[] | undefined>, key: string): string | undefined {
  const value = params[key];
  const first = Array.isArray(value) ? value[0] : value;
  return first === "" ? undefined : first;
}
