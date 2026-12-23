import { useTranslations } from "next-intl";
import { NumberField } from "./form-field";

const LEVELS = ["act_with_approval", "autonomous_within_limits"] as const;

/** When letters are prepared and how many may leave a day. At either level nothing is sent without approval. */
export function PermissionFields({ level = "act_with_approval", cap = 3, followup }: { level?: string; cap?: number; followup?: number }) {
  const t = useTranslations("permission");
  return (
    <>
      <fieldset className="grid gap-3 sm:col-span-2">
        <legend className="mb-2 text-sm font-medium">{t("level")}</legend>
        {LEVELS.map((value) => (
          <label
            key={value}
            className="flex cursor-pointer items-start gap-3 rounded-control border border-line-strong p-4 hover:bg-surface-2 has-checked:border-fg has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring"
          >
            <input type="radio" name="autonomy_level" value={value} defaultChecked={value === level} className="mt-1 size-4 accent-[var(--fg)]" />
            <span>
              <span className="block font-medium">{t(`levels.${value}`)}</span>
              <span className="mt-0.5 block text-sm text-muted">{t(`bodies.${value}`)}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <NumberField name="daily_cap" min={1} max={10} label={t("cap")} hint={t("capHint")} defaultValue={cap} required />
      {followup === undefined ? null : <NumberField name="followup_days" min={0} max={30} label={t("followup")} hint={t("followupHint")} defaultValue={followup} required />}
    </>
  );
}
