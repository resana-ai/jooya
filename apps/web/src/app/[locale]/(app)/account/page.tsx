import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { Bell, Building2, Download, Info, Trash2 } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { connection } from "next/server";
import { Suspense } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { SelectField } from "@/components/form-field";
import { DeleteData } from "@/components/delete-data";
import { Section } from "@/components/parts";
import { copilotUrl } from "@/lib/copilot";
import { getMe } from "@/lib/session";
import { chooseWorkspace } from "@/lib/workspace";
import { env } from "@/lib/env";
import { publicUrl } from "@/lib/oidc";
import { pageLocale, type PageProps, titled } from "@/lib/page";

export const generateMetadata = titled("account");

const MISSING = ["employers", "messengers", "mailbox", "preview"] as const;

/** Core's address is a setting of the server, so it is read with the request and not at build time. */
async function NoticesLink() {
  await connection();
  const t = await getTranslations("account");
  return (
    <Button asChild variant="outline" className="justify-self-start">
      <a href={publicUrl(`${env().OIDC_ISSUER}/account/notifications`)}>
        <Bell aria-hidden /> {t("noticesLink")}
      </a>
    </Button>
  );
}

async function WorkspaceSettings() {
  const [me, t, common] = await Promise.all([getMe(), getTranslations("account"), getTranslations("common")]);
  if (!me?.orgs?.length || !copilotUrl()) return null;
  return (
    <Section icon={<Building2 aria-hidden />} title={t("workspace")} description={t("workspaceBody")}>
      <ActionForm action={chooseWorkspace} success={common("saved")} className="flex min-w-0 flex-wrap items-end gap-3">
        <SelectField
          name="org_id"
          label={t("workspaceChoice")}
          defaultValue={me.org_id ?? ""}
          required
          className="min-w-0 grow basis-56"
          options={[
            ...(!me.org_id ? [{ value: "", label: t("chooseWorkspace") }] : []),
            ...me.orgs.map((org) => ({ value: org.id, label: org.name })),
          ]}
        />
        <SubmitButton>{common("save")}</SubmitButton>
      </ActionForm>
    </Section>
  );
}

export default async function AccountPage({ params }: PageProps) {
  await pageLocale(params);
  const t = await getTranslations("account");
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("title")} description={t("description")} />
      <div className="grid gap-5">
        <Suspense fallback={null}>
          <WorkspaceSettings />
        </Suspense>
        <Section icon={<Info aria-hidden />} title={t("missing")} description={t("missingBody")}>
          <dl className="grid gap-4 text-sm">
            {MISSING.map((key) => (
              <div key={key}>
                <dt className="font-medium">{t(`not.${key}`)}</dt>
                <dd className="mt-0.5 text-muted">{t(`instead.${key}`)}</dd>
              </div>
            ))}
          </dl>
        </Section>
        <Section icon={<Bell aria-hidden />} title={t("notices")} description={t("noticesBody")}>
          <Suspense fallback={null}>
            <NoticesLink />
          </Suspense>
        </Section>
        <Section icon={<Download aria-hidden />} title={t("export")} description={t("exportBody")}>
          <Button asChild variant="outline" className="justify-self-start">
            {/* a download from the route handler, not a page */}
            <a href="/api/export" download>
              <Download aria-hidden /> {t("export")}
            </a>
          </Button>
        </Section>
        <Section icon={<Trash2 aria-hidden />} title={t("delete")} description={t("deleteBody")}>
          <DeleteData />
        </Section>
      </div>
    </div>
  );
}
