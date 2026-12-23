import { useLocale, useTranslations } from "next-intl";
import { formatter } from "@/lib/format";
import { ruleValue } from "./hunt-steps";

/** A rule as a sentence: "Leave out openings that name no pay". */
export function RuleText({ kind, value }: { kind: string; value: string }) {
  const t = useTranslations("rules");
  const modes = useTranslations("opportunities");
  const f = formatter(useLocale());
  return t.rich(`say.${kind}` as "say.no_pay", {
    value: ruleValue(kind, value, f.money, (mode) => modes(`modes.${mode}` as "modes.remote")),
    q: (text) => <bdi>{text}</bdi>,
  });
}
