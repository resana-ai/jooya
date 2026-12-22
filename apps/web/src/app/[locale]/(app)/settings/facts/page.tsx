import { PageHeader } from "@resana/ui/page-header";
import { ListChecks, Plus, X } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { SelectField, TextField } from "@/components/form-field";
import { Section } from "@/components/parts";
import { ResumeFile } from "@/components/resume-file";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { addFact, removeFact } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("facts");

const KINDS = ["skill", "experience", "project", "education"] as const;

export default async function FactsPage({ params, searchParams }: PageProps) {
  await pageLocale(params);
  await withProfile();
  const t = await getTranslations("facts");
  const given = await searchParams; // from an assistant's link; the person still presses the button
  const facts = unwrap(await (await api()).GET("/v1/seekers/me/facts"));
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("title")} description={t("description")} />
      <div className="grid gap-5">
        <Section icon={<Plus aria-hidden />} title={t("add")}>
          <ActionForm action={addFact} success={t("added")} reset className="grid items-start gap-4 sm:grid-cols-[10rem_minmax(0,1fr)]">
            <SelectField name="category" label={t("kind")} defaultValue={KINDS.find((kind) => kind === given.category) ?? "experience"} options={KINDS.map((value) => ({ value, label: t(`kinds.${value}`) }))} />
            <TextField name="content" label={t("content")} hint={t("contentHint")} required minLength={2} maxLength={300} dir="auto" defaultValue={typeof given.content === "string" ? given.content.slice(0, 300) : undefined} />
            <SubmitButton className="justify-self-start sm:col-span-2"><Plus aria-hidden /> {t("add")}</SubmitButton>
          </ActionForm>
        </Section>
        <ResumeFile />
        {KINDS.map((kind) => {
          const items = facts.filter((fact) => fact.category === kind);
          return items.length ? (
            <Section key={kind} icon={<ListChecks aria-hidden />} title={t(`plural.${kind}`)}>
              <ul className={kind === "skill" ? "flex flex-wrap gap-2" : "grid gap-2"}>
                {items.map((fact) => (
                  <li key={fact.id} className="flex items-center justify-between gap-2 rounded-control bg-surface-2 ps-3 text-sm">
                    <span dir="auto" className="min-w-0 break-words py-1.5">
                      {fact.content}
                    </span>
                    <ActionButton
                      action={removeFact}
                      fields={{ id: fact.id }}
                      variant="ghost"
                      size="icon-sm"
                      aria-label={t("remove", { fact: fact.content })}
                      confirm={{ title: t("removeTitle"), description: t("removeBody"), label: t("removeLabel"), tone: "danger" }}
                    >
                      <X aria-hidden />
                    </ActionButton>
                  </li>
                ))}
              </ul>
            </Section>
          ) : null;
        })}
        {facts.length ? null : <p className="text-sm text-muted">{t("empty")}</p>}
      </div>
    </div>
  );
}
