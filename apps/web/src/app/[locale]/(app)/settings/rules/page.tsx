import { PageHeader } from "@resana/ui/page-header";
import { Check, Filter, Lightbulb, Plus, Power, Trash2, X } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { Disclosure, Section } from "@/components/parts";
import { RuleEditor } from "@/components/rule-editor";
import { RuleText } from "@/components/rule-text";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { removeRule, switchRule } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("rules");

export default async function RulesPage({ params }: PageProps) {
  await pageLocale(params);
  await withProfile();
  const t = await getTranslations("rules");
  const rules = unwrap(await (await api()).GET("/v1/rules"));
  const proposed = rules.filter((rule) => rule.status === "proposed");
  const own = rules.filter((rule) => rule.status !== "proposed");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <div className="grid gap-5">
        {proposed.length ? (
          <Section icon={<Lightbulb aria-hidden />} title={t("proposed")} description={t("proposedBody")}>
            <ul className="grid gap-4">
              {proposed.map((rule) => (
                <li key={rule.id} className="grid gap-3 rounded-control border border-line-strong p-4">
                  <p className="font-medium">
                    <RuleText kind={rule.kind} value={rule.value} />
                  </p>
                  <div className="text-sm text-muted">
                    <p>{t("because", { n: rule.because?.length ?? 0 })}</p>
                    <ul className="mt-1 list-inside list-disc">
                      {rule.because?.map((opening) => (
                        <li key={opening.id}>
                          <AppLink href={`/opportunities/${opening.id}`} className="underline underline-offset-4">
                            <bdi>{opening.title}</bdi>
                          </AppLink>{" "}
                          <bdi>{opening.company_name}</bdi>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <ActionButton action={switchRule} fields={{ id: rule.id, status: "active" }} success={t("accepted")}>
                      <Check aria-hidden /> {t("accept")}
                    </ActionButton>
                    <ActionButton action={removeRule} fields={{ id: rule.id }} variant="outline" success={t("declined")}>
                      <X aria-hidden /> {t("decline")}
                    </ActionButton>
                  </div>
                  <Disclosure title={t("changeFirst")}>
                    <RuleEditor rule={{ id: rule.id, kind: rule.kind, value: rule.value }} />
                  </Disclosure>
                </li>
              ))}
            </ul>
          </Section>
        ) : null}
        <Section icon={<Filter aria-hidden />} title={t("yours")} description={t("yoursBody")}>
          {own.length ? (
            <ul className="divide-y divide-line">
              {own.map((rule) => {
                const on = rule.status === "active";
                return (
                  <li key={rule.id} className="grid gap-3 py-4 first:pt-0 last:pb-0">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="font-medium">
                          <RuleText kind={rule.kind} value={rule.value} />
                        </p>
                        <p className="text-sm text-muted">
                          {t(on ? "on" : "off")} · {t(rule.origin === "learned" ? "learned" : "byYou")}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <ActionButton action={switchRule} fields={{ id: rule.id, status: on ? "off" : "active" }} variant="outline" size="sm">
                          <Power aria-hidden /> {t(on ? "turnOff" : "turnOn")}
                        </ActionButton>
                        <ActionButton action={removeRule} fields={{ id: rule.id }} variant="ghost" size="sm" confirm={{ title: t("removeTitle"), description: t("removeBody"), label: t("remove"), tone: "danger" }}>
                          <Trash2 aria-hidden /> {t("remove")}
                        </ActionButton>
                      </div>
                    </div>
                    {rule.kind === "no_pay" ? null : (
                      <Disclosure title={t("change")}>
                        <RuleEditor key={rule.value} rule={{ id: rule.id, kind: rule.kind, value: rule.value }} />
                      </Disclosure>
                    )}
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-sm text-muted">{t("empty")}</p>
          )}
        </Section>
        <Section icon={<Plus aria-hidden />} title={t("new")}>
          <RuleEditor />
        </Section>
      </div>
    </>
  );
}
