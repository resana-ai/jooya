import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { Check, MessageCircle, Search, ShieldCheck, User } from "lucide-react";
import { redirect } from "next/navigation";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { CriteriaFields } from "@/components/criteria-fields";
import { AreaField } from "@/components/form-field";
import { Section } from "@/components/parts";
import { PermissionFields } from "@/components/permission-fields";
import { ProductFigure } from "@/components/product-figure";
import { getPathname } from "@/i18n/navigation";
import { start } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { getMe } from "@/lib/session";

export const generateMetadata = titled("start");

export default async function StartPage({ params }: PageProps) {
  await pageLocale(params);
  const me = await getMe();
  const locale = await getLocale();
  if (me?.onboarded) redirect(getPathname({ href: "/today" as "/", locale }));
  const t = await getTranslations("start");
  const comma = locale === "fa" ? "، " : ", ";
  return (
    <>
      <div className="workspace-intro">
        <PageHeader
          title={t("title")}
          description={t("description")}
          actions={
            <Button asChild variant="outline">
              <AppLink href="/chat">
                <MessageCircle aria-hidden /> {t("byChat")}
              </AppLink>
            </Button>
          }
        />
        <ProductFigure panel scene="settings" />
      </div>
      <ActionForm action={start} className="grid gap-5">
        <Section icon={<Search aria-hidden />} title={t("want")}>
          <div className="grid gap-4 sm:grid-cols-2">
            <CriteriaFields comma={comma} />
          </div>
        </Section>
        <Section icon={<User aria-hidden />} title={t("you")} description={t("youBody")}>
          <AreaField name="skills" label={t("skills")} hint={t("skillsHint")} rows={2} maxLength={3000} dir="auto" required />
        </Section>
        <Section icon={<ShieldCheck aria-hidden />} title={t("limits")}>
          <div className="grid gap-4 sm:grid-cols-2">
            <PermissionFields />
            <AreaField name="blocked" label={t("blocked")} hint={t("blockedHint")} rows={2} maxLength={3000} dir="auto" className="sm:col-span-2" />
          </div>
        </Section>
        <Alert>{t("promise")}</Alert>
        <SubmitButton size="lg" className="justify-self-start">
          <Check aria-hidden /> {t("save")}
        </SubmitButton>
      </ActionForm>
    </>
  );
}
