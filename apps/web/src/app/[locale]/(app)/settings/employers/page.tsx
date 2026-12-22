import { Ban, Building2, Undo2 } from "lucide-react";
import { Badge } from "@resana/ui/badge";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations } from "next-intl/server";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { TextField } from "@/components/form-field";
import { Section } from "@/components/parts";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { blockEmployer, unblockEmployer } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("employers");

export default async function EmployersPage({ params }: PageProps) {
  await pageLocale(params);
  await withProfile();
  const t = await getTranslations("employers");
  const blocked = unwrap(await (await api()).GET("/v1/seekers/me/blocked-employers"));
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("title")} description={t("description")} />
      <div className="grid gap-5">
        <Section icon={<Ban aria-hidden />} title={t("add")}>
          <ActionForm action={blockEmployer} success={t("added")} reset className="grid items-start gap-4 sm:grid-cols-2">
            <TextField name="employer_name" label={t("name")} required minLength={2} maxLength={255} dir="auto" />
            <TextField name="domains" label={t("domains")} hint={t("domainsHint")} maxLength={1000} dir="ltr" />
            <label className="flex min-h-11 items-center gap-3 text-sm sm:col-span-2">
              <input type="checkbox" name="is_current_employer" className="size-5 accent-[var(--fg)]" />
              {t("current")}
            </label>
            <SubmitButton className="justify-self-start sm:col-span-2"><Ban aria-hidden /> {t("add")}</SubmitButton>
          </ActionForm>
        </Section>
        <Section icon={<Building2 aria-hidden />} title={t("list")}>
          {blocked.length ? (
            <ul className="divide-y divide-line">
              {blocked.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="flex flex-wrap items-center gap-2 font-medium">
                      <bdi>{item.employer_name}</bdi>
                      {item.is_current_employer ? <Badge>{t("currentBadge")}</Badge> : null}
                    </p>
                    {item.domains.length ? (
                      <p dir="ltr" className="text-sm text-muted rtl:text-end">
                        {item.domains.join(", ")}
                      </p>
                    ) : null}
                  </div>
                  <ActionButton
                    action={unblockEmployer}
                    fields={{ id: item.id }}
                    variant="outline"
                    size="sm"
                    aria-label={t("unblockName", { name: item.employer_name })}
                    confirm={{ title: t("unblock"), description: t("unblockBody", { name: item.employer_name }), label: t("unblock"), tone: "danger" }}
                  >
                    <Undo2 aria-hidden /> {t("unblock")}
                  </ActionButton>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">{t("empty")}</p>
          )}
        </Section>
      </div>
    </div>
  );
}
