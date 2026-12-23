import { ChevronDown, SlidersHorizontal } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { formatter } from "@/lib/format";
import { AreaField, NumberField, SelectField, TextField } from "./form-field";

const MODES = ["any", "remote_only", "hybrid", "on_site"] as const;

export interface Criteria {
  target_roles: string[];
  cities: string[];
  remote_preference: string;
  min_salary: number | null;
  contract_types?: string[];
  levels?: string[];
  max_age_days?: number | null;
}

const CONTRACTS = ["full_time", "part_time", "contract", "internship"] as const;
const LEVELS = ["intern", "junior", "mid", "senior", "lead"] as const;

function Choices({ name, legend, options, chosen = [] }: { name: string; legend: string; options: { value: string; label: string }[]; chosen?: string[] }) {
  return (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-sm font-medium">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map(({ value, label }) => (
          <label key={value} className="inline-flex min-h-10 cursor-pointer items-center rounded-control border border-line-strong px-3 text-sm hover:bg-surface-2 has-checked:border-fg has-checked:bg-surface-2 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring">
            <input type="checkbox" name={name} value={value} defaultChecked={chosen.includes(value)} className="me-2 size-4 accent-[var(--fg)]" />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** What few people need. A posting that says nothing about it is never left out. */
export function MoreCriteria({ value }: { value?: Pick<Criteria, "contract_types" | "levels" | "max_age_days"> }) {
  const t = useTranslations("criteria");
  const set = Boolean(value?.contract_types?.length || value?.levels?.length || value?.max_age_days);
  return (
    <details open={set} className="group rounded-control border border-line p-4 sm:col-span-2">
      <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
        <SlidersHorizontal aria-hidden className="size-4" /> {t("more")}
        <ChevronDown aria-hidden className="ms-auto size-4 text-muted transition-transform group-open:rotate-180" />
      </summary>
      <div className="mt-4 grid gap-5">
        <p className="text-sm text-muted">{t("moreHint")}</p>
        <Choices name="contract_types" legend={t("contract")} chosen={value?.contract_types} options={CONTRACTS.map((v) => ({ value: v, label: t(`contracts.${v}`) }))} />
        <Choices name="levels" legend={t("level")} chosen={value?.levels} options={LEVELS.map((v) => ({ value: v, label: t(`levels.${v}`) }))} />
        <NumberField name="max_age_days" min={1} max={90} label={t("age")} hint={t("ageHint")} defaultValue={value?.max_age_days ?? ""} className="sm:max-w-xs" />
      </div>
    </details>
  );
}

/** What to look for; the same questions when starting and later. */
export function CriteriaFields({ value, comma }: { value?: Criteria; comma: string }) {
  const t = useTranslations("criteria");
  const f = formatter(useLocale());
  return (
    <>
      <AreaField name="target_roles" label={t("roles")} hint={t("commas")} defaultValue={value?.target_roles.join(comma)} required rows={2} maxLength={1200} dir="auto" className="sm:col-span-2" />
      <div className="grid items-start gap-4 sm:col-span-2 md:grid-cols-3">
        <TextField name="cities" label={t("cities")} hint={t("citiesHint")} defaultValue={value?.cities.join(comma)} maxLength={1000} dir="auto" />
        <SelectField name="remote_preference" label={t("mode")} defaultValue={value?.remote_preference ?? "any"} options={MODES.map((mode) => ({ value: mode, label: t(`modes.${mode}`) }))} />
        <TextField
          name="min_salary"
          label={t("salary")}
          hint={t("salaryHint")}
          inputMode="numeric"
          defaultValue={value?.min_salary ? f.number(Math.round(value.min_salary / 10)) : undefined}
          maxLength={20}
        />
      </div>
    </>
  );
}
