"use client";

import { Save } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";
import { readSearch, saveSearch, trySearch } from "@/lib/mutations";
import { WEEK } from "@/lib/view";
import { ActionForm, SubmitButton } from "./action-form";
import { CriteriaFields, MoreCriteria } from "./criteria-fields";
import { NumberField, SelectField, TextField } from "./form-field";
import { Sentence, useSentenceDraft } from "./sentence";
import { Trial } from "./trial";

type Saved = components["schemas"]["SearchResponse"];
type Draft = Partial<Saved> & { target_roles: string[] };

/** One search: what to look for, when and how much. A new one can start from a sentence. */
export function SearchEditor({ search }: { search?: Saved }) {
  const t = useTranslations("mySearches");
  const criteria = useTranslations("criteria");
  const common = useTranslations("common");
  const f = formatter(useLocale());
  // A saved search arrives again after a successful update. Only a new search has a local proposal.
  const [proposal, setDraft] = useState<Draft>();
  const draft = search ?? proposal;
  const sentence = useSentenceDraft();
  const [version, setVersion] = useState(0);
  const days = draft?.days?.length || search ? (draft?.days ?? []) : [5, 6, 0, 1, 2];
  return (
    <div className="grid gap-5">
      {search ? null : (
        <Sentence
          key={sentence.version}
          form={sentence}
          label={t("sentence")}
          hint={t("sentenceHint")}
          read={readSearch}
          onRead={(read) => {
            setDraft({ ...read, remote_preference: read.remote_preference as Saved["remote_preference"] });
            setVersion((n) => n + 1);
          }}
        />
      )}
      <ActionForm
        key={`${version}-${search?.version ?? 0}`}
        action={saveSearch}
        onEdit={sentence.onEdit}
        success={common("saved")}
        onClearDraft={() => {
          if (search) return;
          sentence.onSave();
          setDraft(undefined);
          setVersion((n) => n + 1);
        }}
        className="grid gap-4 sm:grid-cols-2"
      >
        {search ? <input type="hidden" name="id" value={search.id} /> : null}
        <TextField name="name" label={t("name")} hint={t("nameHint")} defaultValue={draft?.name ?? ""} maxLength={80} dir="auto" className="sm:col-span-2" />
        <CriteriaFields
          value={draft ? { target_roles: draft.target_roles, cities: draft.cities ?? [], remote_preference: draft.remote_preference ?? "any", min_salary: draft.min_salary ?? null } : undefined}
          comma={f.locale === "fa" ? "، " : ", "}
        />
        <NumberField name="min_match_score" min={0} max={100} label={criteria("score")} hint={criteria("scoreHint")} defaultValue={draft?.min_match_score ?? 70} required />
        <NumberField name="daily_limit" min={1} max={50} label={t("limit")} hint={t("limitHint")} defaultValue={draft?.daily_limit ?? ""} />
        <SelectField name="hour" label={t("hour")} hint={t("hourHint")} defaultValue={String(draft?.hour ?? 8)} options={Array.from({ length: 24 }, (_, hour) => ({ value: String(hour), label: f.digits(`${String(hour).padStart(2, "0")}:00`) }))} />
        <fieldset>
          <legend className="mb-2 text-sm font-medium">{t("days")}</legend>
          <div className="flex flex-wrap gap-2">
            {WEEK.map((day) => (
              <label key={day} className="inline-flex min-h-10 cursor-pointer items-center rounded-control border border-line-strong px-3 text-sm hover:bg-surface-2 has-checked:border-fg has-checked:bg-surface-2 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring">
                <input type="checkbox" name="days" value={day} defaultChecked={days.includes(day)} className="me-2 size-4 accent-[var(--fg)]" />
                {t(`weekdays.${day}`)}
              </label>
            ))}
          </div>
        </fieldset>
        <MoreCriteria value={search} />
        <label className="flex items-center gap-2 text-sm sm:col-span-2">
          <input type="checkbox" name="is_active" defaultChecked={draft?.is_active ?? true} className="size-4 accent-[var(--fg)]" /> {t("active")}
        </label>
        <Trial action={trySearch} />
        <SubmitButton className="justify-self-start sm:col-span-2"><Save aria-hidden /> {common("save")}</SubmitButton>
      </ActionForm>
    </div>
  );
}
