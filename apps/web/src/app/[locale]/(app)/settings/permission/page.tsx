import { Gauge, Save, ShieldCheck } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { Facts, Section } from "@/components/parts";
import { PermissionFields } from "@/components/permission-fields";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { savePermission } from "@/lib/mutations";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { withProfile } from "@/lib/session";

export const generateMetadata = titled("permission");

function proposed(value: string | string[] | undefined, min: number, max: number) {
  const number = typeof value === "string" && /^\d{1,2}$/.test(value) ? Number(value) : undefined;
  return number !== undefined && number >= min && number <= max ? number : undefined;
}

export default async function PermissionPage({ params, searchParams }: PageProps) {
  await pageLocale(params);
  const me = await withProfile();
  const t = await getTranslations("permission");
  const common = await getTranslations("common");
  const f = formatter(await getLocale());
  const seeker = unwrap(await (await api()).GET("/v1/seekers/me"));
  // an assistant's link may propose values; nothing changes until the person saves
  const given = await searchParams;
  const level = given.autonomy_level === "act_with_approval" || given.autonomy_level === "autonomous_within_limits" ? given.autonomy_level : seeker.autonomy_level;
  const cap = proposed(given.daily_cap, 1, 10) ?? seeker.daily_cap;
  const followup = proposed(given.followup_days, 0, 30) ?? seeker.followup_days;
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("title")} description={t("description")} />
      <div className="grid gap-5">
        <Alert>{t("always")}</Alert>
        <Section icon={<ShieldCheck aria-hidden />} title={t("rules")}>
          <ActionForm key={`${level}${cap}-${followup}`} action={savePermission} success={common("saved")} className="grid gap-4 sm:grid-cols-2">
            <PermissionFields level={level} cap={cap} followup={followup} />
            <SubmitButton className="justify-self-start sm:col-span-2"><Save aria-hidden /> {common("save")}</SubmitButton>
          </ActionForm>
        </Section>
        <Section icon={<Gauge aria-hidden />} title={t("used")}>
          <Facts
            items={[
              [t("today"), t("of", { used: f.number(me.sent_today), limit: f.number(me.daily_cap) })],
              [t("month"), t("of", { used: f.number(me.sent_this_month), limit: f.number(me.monthly_limit) })],
            ]}
          />
        </Section>
      </div>
    </div>
  );
}
