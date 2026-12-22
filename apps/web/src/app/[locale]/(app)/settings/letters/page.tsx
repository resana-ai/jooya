import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { PenLine, Save } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { AreaField, SelectField } from "@/components/form-field";
import { Section } from "@/components/parts";
import { ProductFigure } from "@/components/product-figure";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { saveLetterStyle } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("letters");

export default async function LettersPage({ params }: PageProps) {
  await pageLocale(params);
  await withProfile();
  const t = await getTranslations("letters");
  const common = await getTranslations("common");
  const { letter_style: style } = unwrap(await (await api()).GET("/v1/seekers/me"));
  const options = <T extends string>(name: "languages" | "tones" | "lengths", values: readonly T[]) => values.map((value) => ({ value, label: t(`${name}.${value}` as "tones.plain") }));
  return (
    <>
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel scene="settings" />
      </div>
      <Section icon={<PenLine aria-hidden />} title={t("form")}>
        <ActionForm action={saveLetterStyle} success={common("saved")} keep className="grid gap-4 sm:grid-cols-3">
          <SelectField name="language" label={t("language")} hint={t("languageHint")} defaultValue={style?.language ?? "fa"} options={options("languages", ["fa", "en"] as const)} />
          <SelectField name="tone" label={t("tone")} defaultValue={style?.tone ?? "formal"} options={options("tones", ["formal", "plain", "warm"] as const)} />
          <SelectField name="length" label={t("length")} hint={t("lengthHint")} defaultValue={style?.length ?? "medium"} options={options("lengths", ["medium", "short"] as const)} />
          <AreaField name="closing" label={t("closing")} hint={t("closingHint")} defaultValue={style?.closing ?? ""} maxLength={200} rows={2} dir="auto" className="sm:col-span-3" />
          <Alert className="sm:col-span-3">{t("facts")}</Alert>
          <SubmitButton className="justify-self-start sm:col-span-3"><Save aria-hidden /> {common("save")}</SubmitButton>
        </ActionForm>
      </Section>
    </>
  );
}
