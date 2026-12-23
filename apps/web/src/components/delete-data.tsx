"use client";

import { Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ActionResult } from "@/lib/action-result";
import { ActionButton } from "./action-form";

export function DeleteData() {
  const t = useTranslations("account");
  const errors = useTranslations("errors");
  const locale = useLocale();
  const erase = async (): Promise<ActionResult> => {
    const result = await fetch("/api/auth/data", {
      method: "DELETE",
      headers: { "X-Jooya-Confirm": "erase" },
      redirect: "error",
    }).catch(() => undefined);
    const prefix = locale === "en" ? "/en" : "";
    if (result?.status === 401) {
      // Renewal returns to the confirmation screen. It must never replay the deletion.
      window.location.assign(`/api/auth/refresh?returnTo=${encodeURIComponent(prefix + "/account")}`);
      return { ok: true };
    }
    if (result?.status !== 204) {
      return { ok: false, error: { status: result?.status ?? 504, title: errors("genericTitle"), detail: errors("genericBody") } };
    }
    window.location.replace(`${prefix}/?deleted=1`);
    return { ok: true };
  };
  return (
    <ActionButton
      action={erase}
      variant="danger"
      className="justify-self-start"
      confirm={{ title: t("delete"), description: t("deleteBody"), label: t("delete"), tone: "danger" }}
    >
      <Trash2 aria-hidden /> {t("delete")}
    </ActionButton>
  );
}
