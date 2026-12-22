import { Save, SlidersHorizontal } from "lucide-react";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { CriteriaFields, MoreCriteria } from "@/components/criteria-fields";
import { NumberField } from "@/components/form-field";
import { Section } from "@/components/parts";
import { ProductFigure } from "@/components/product-figure";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { saveCriteria } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("criteria");

export default async function CriteriaPage({ params }: PageProps) {
  await pageLocale(params);
  await withProfile();
  const t = await getTranslations("criteria");
  const common = await getTranslations("common");
  const comma = (await getLocale()) === "fa" ? "، " : ", ";
  const { criteria } = unwrap(await (await api()).GET("/v1/seekers/me"));
  return (
    <>
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel scene="settings" />
      </div>
      <Section icon={<SlidersHorizontal aria-hidden />} title={t("form")}>
        <ActionForm key={criteria?.version} action={saveCriteria} success={common("saved")} className="grid gap-4 sm:grid-cols-2">
          <CriteriaFields value={criteria ?? undefined} comma={comma} />
          <NumberField name="min_match_score" min={0} max={100} label={t("score")} hint={t("scoreHint")} defaultValue={criteria?.min_match_score ?? 70} required />
          <MoreCriteria value={criteria ?? undefined} />
          <SubmitButton className="justify-self-start sm:col-span-2"><Save aria-hidden /> {common("save")}</SubmitButton>
        </ActionForm>
      </Section>
    </>
  );
}
