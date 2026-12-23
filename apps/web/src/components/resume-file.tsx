import { Button } from "@resana/ui/button";
import { Download, FileText, Trash2 } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { removeResume } from "@/lib/mutations";
import { productName } from "@/lib/products";
import { ActionButton } from "./action-form";
import { Section } from "./parts";

/** The résumé the person took over from another product. */
export async function ResumeFile() {
  const t = await getTranslations("resume");
  const f = formatter(await getLocale());
  const resume = unwrap(await (await api()).GET("/v1/resume"));
  if (!resume) return null;
  return (
    <Section icon={<FileText aria-hidden />} title={t("title")} description={t("description")}>
      <div className="flex items-center gap-3 rounded-control bg-surface-2 p-4">
        <FileText aria-hidden className="size-6 shrink-0 text-muted" />
        <div className="min-w-0">
          <p className="break-words font-medium">
            <bdi>{resume.name}</bdi>
          </p>
          <p className="text-sm text-muted">{t("from", { product: productName(resume.from_product, f.locale), date: f.date(resume.created_at) })}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-3">
        <Button asChild variant="outline" size="sm">
          {/* a download from the route handler, not a page */}
          <a href="/api/resume">
            <Download aria-hidden /> {t("download")}
          </a>
        </Button>
        <ActionButton action={removeResume} variant="ghost" size="sm" confirm={{ title: t("remove"), description: t("removeBody"), label: t("remove"), tone: "danger" }}>
          <Trash2 aria-hidden /> {t("remove")}
        </ActionButton>
      </div>
    </Section>
  );
}
