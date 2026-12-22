import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { ArrowUpRight, FileText, ListChecks, Save, X } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { Section } from "@/components/parts";
import { api, isProblem } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { env } from "@/lib/env";
import { formatter } from "@/lib/format";
import { acceptImport } from "@/lib/mutations";
import { pageLocale, type RecordProps, titled } from "@/lib/page";
import { productName } from "@/lib/products";

export const generateMetadata = titled("import");

const REASONS: Record<number, "gone" | "tooLarge" | "wrongType" | undefined> = { 404: "gone", 422: "gone", 413: "tooLarge", 415: "wrongType" };

/** Another product sends the person's résumé here through Core. It is kept only after they say so. */
export default async function ImportPage({ params }: RecordProps) {
  await pageLocale(params);
  const { id } = await params;
  const t = await getTranslations("import");
  const f = formatter(await getLocale());
  const locale = f.locale === "en" ? "en" : "fa";
  const client = await api();
  const result = await client.GET("/v1/imports/{handoff_id}", { params: { path: { handoff_id: id } } });
  const { status } = result.response;
  const reason = REASONS[status] ?? (isProblem(result.error) && result.error.code === "imports-not-enabled" ? "notEnabled" : undefined);
  if (reason) {
    return (
      <div className="mx-auto max-w-2xl">
      <PageHeader title={t("title")} />
      <Card>
        <EmptyState
          art="document"
          product={BRAND_ID}
          locale={locale}
          title={t(reason)}
          description={reason === "gone" ? t("goneBody") : reason === "notEnabled" ? t("notEnabledBody") : undefined}
          actions={
            <Button asChild variant="outline">
              <AppLink href="/settings/facts"><ListChecks aria-hidden /> {t("back")}</AppLink>
            </Button>
          }
        />
      </Card>
      </div>
    );
  }
  const file = unwrap(result);
  const before = unwrap(await client.GET("/v1/resume"));
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader title={t("title")} description={t("description", { product: productName(file.from_product, f.locale) })} />
      <Section icon={<FileText aria-hidden />} title={t("file")}>
        <div className="flex items-center gap-3 rounded-control bg-surface-2 p-4">
          <FileText aria-hidden className="size-6 shrink-0 text-muted" />
          <div className="min-w-0">
            <p className="break-words font-medium">
              <bdi>{file.name}</bdi>
            </p>
            <p className="text-sm text-muted">{t("from", { product: productName(file.from_product, f.locale), size: Math.max(1, Math.round(file.size / 1024)) })}</p>
          </div>
        </div>
        <p className="text-sm text-muted">{t("use")}</p>
        {file.from_product === "vitrin" ? (
          <div className="grid gap-2 rounded-control border border-line p-4">
            <p className="text-sm font-medium">{t("direct")}</p>
            <p className="text-sm text-muted">{t("directReview")}</p>
            <Button asChild variant="outline" className="min-h-11 h-auto justify-self-start whitespace-normal">
              <a href={`${env().OIDC_PUBLIC_ISSUER ?? env().OIDC_ISSUER}/account/resume/import/${encodeURIComponent(id)}?lang=${locale}`}>
                {t("reviewFile")} <ArrowUpRight aria-hidden />
              </a>
            </Button>
          </div>
        ) : null}
        <div className="flex flex-wrap gap-3">
          <ActionButton
            action={acceptImport}
            fields={{ id }}
            confirm={{ title: t("save"), description: before ? t("replaces", { name: before.name }) : t("saveBody"), label: t("save") }}
          >
            <Save aria-hidden /> {t("save")}
          </ActionButton>
          <Button asChild variant="ghost">
            <AppLink href="/today"><X aria-hidden /> {t("leave")}</AppLink>
          </Button>
        </div>
      </Section>
    </div>
  );
}
