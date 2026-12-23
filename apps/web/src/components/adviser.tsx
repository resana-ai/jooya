import { ArrowLeft, EyeOff, FileText, ListTodo, PenLine } from "lucide-react";
import { Button } from "@resana/ui/button";
import { getLocale, getTranslations } from "next-intl/server";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";
import { hideAdvice, prepareLetter, proposeFollowup } from "@/lib/mutations";
import { ActionButton } from "./action-form";
import { AppLink } from "./app-link";
import { Section } from "./parts";

type Advice = components["schemas"]["AdviceResponse"];

/** Where the step is done, when it is a page and not a button. */
function pageOf(advice: Advice): string {
  switch (advice.kind) {
    case "letter":
      return `/approvals/${advice.target_id}`;
    case "rules":
      return "/settings/rules";
    case "facts":
    case "missing":
      return "/settings/facts";
    case "empty_search":
      return "/settings/searches";
    default:
      return `/applications/${advice.target_id}`;
  }
}

/** Up to four next steps from the person's own rows. Works without AI; "Not useful" is remembered. */
export async function Adviser({ opening }: { opening?: string }) {
  const { data } = await (await api()).GET("/v1/advice", { params: { query: opening ? { opportunity_id: opening } : {} } });
  const steps = (data ?? []).filter((advice) =>
    !opening || (advice.kind !== "prepare" && advice.kind !== "letter")
  );
  if (!steps.length) return null;
  const t = await getTranslations("adviser");
  const f = formatter(await getLocale());
  return (
    <Section icon={<ListTodo aria-hidden />} title={t(opening ? "onReview" : "title")} description={opening ? undefined : t("body")}>
      <ul className="divide-y divide-line">
        {steps.map((advice) => {
          const about = f.list([advice.title, advice.company]);
          const rule = advice.detail && t.has(`rule.${advice.detail}`) ? advice.detail : null;
          return (
            <li key={advice.key} className="grid gap-2 py-4 first:pt-0 last:pb-0">
              <p className="font-medium">{t(`${advice.kind}.do`)}</p>
              <p className="text-sm text-muted">
                {t.rich(`${advice.kind}.why`, {
                  about,
                  n: advice.count ?? 0,
                  date: !advice.at ? "" : advice.kind === "interview" ? f.dateTime(advice.at) : f.day(advice.at),
                  detail: advice.detail ?? "",
                  q: (words) => <bdi>{words}</bdi>,
                })}
                {advice.kind === "empty_search" && rule ? ` ${t(`rule.${rule}` as "rule.pay", { n: advice.count ?? 0 })}` : null}
              </p>
              <div className="flex flex-wrap gap-2">
                {advice.kind === "followup" && advice.target_id ? (
                  <ActionButton action={proposeFollowup} fields={{ id: advice.target_id }} size="sm" variant="outline">
                    <PenLine aria-hidden /> {t("followup.label")}
                  </ActionButton>
                ) : advice.kind === "prepare" && advice.target_id ? (
                  <ActionButton action={prepareLetter} fields={{ id: advice.target_id }} size="sm" variant="outline">
                    <FileText aria-hidden /> {t("prepare.label")}
                  </ActionButton>
                ) : advice.kind === "ask_pay" ? null : (
                  <Button asChild size="sm" variant="outline">
                    <AppLink href={pageOf(advice)}>
                      {t(`${advice.kind}.label`)} <ArrowLeft aria-hidden className="ltr:rotate-180" />
                    </AppLink>
                  </Button>
                )}
                <ActionButton action={hideAdvice} fields={{ key: advice.key }} size="sm" variant="ghost" success={t("hidden")}>
                  <EyeOff aria-hidden /> {t("hide")}
                </ActionButton>
              </div>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}
