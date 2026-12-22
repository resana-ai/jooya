"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { X } from "lucide-react";
import { unstable_rethrow } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { ActionButton } from "@/components/action-form";
import { cancelApplication } from "@/lib/mutations";

/** Cancellation competes with the send worker. Only a confirmed cancellation can promise no delivery. */
export function TakeBack({ id, job, employer }: { id: string; job: string; employer: string }) {
  const t = useTranslations("applications");
  const [unknown, setUnknown] = useState(false);
  const check = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (unknown) check.current?.focus();
  }, [unknown]);

  async function cancel(form: FormData) {
    try {
      const result = await cancelApplication(form);
      if (!result.ok && (result.error.status === 409 || result.error.status >= 500)) {
        setUnknown(true);
        return { ...result, error: { ...result.error, handledInline: true } };
      }
      return result;
    } catch (error) {
      unstable_rethrow(error);
      setUnknown(true);
      return { ok: false as const, error: { status: 504, handledInline: true, title: t("verifyCancellation") } };
    }
  }

  if (unknown) {
    return (
      <Alert tone="warning" title={t("verifyCancellation")}>
        <p>{t("verifyCancellationBody")}</p>
        <Button ref={check} className="mt-3" variant="outline" onClick={() => window.location.reload()}>
          {t("readStatus")}
        </Button>
      </Alert>
    );
  }

  return (
    <ActionButton
      action={cancel}
      fields={{ id }}
      variant="danger"
      success={t("cancelled")}
      confirm={{ title: t("cancel"), description: t("cancelBody", { employer, job }), label: t("cancel"), dismissLabel: t("keepApplication"), tone: "danger" }}
    >
      <X aria-hidden /> {t("cancel")}
    </ActionButton>
  );
}
