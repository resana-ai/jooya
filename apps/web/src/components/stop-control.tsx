"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@resana/ui/dialog";
import { OctagonX, Play } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { formatter } from "@/lib/format";
import { resume, stop } from "@/lib/mutations";
import { ActionButton, ActionForm, SubmitButton } from "./action-form";
import { SelectField } from "./form-field";

/** On every page: takes back what has not left yet and pauses Jooya. */
export function StopControl() {
  const t = useTranslations("stop");
  const common = useTranslations("common");
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" aria-label={t("title")} className="max-sm:size-10 max-sm:px-0">
          <OctagonX aria-hidden /> <span className="max-sm:sr-only">{t("button")}</span>
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("title")}</DialogTitle>
          <DialogDescription>{t("body")}</DialogDescription>
        </DialogHeader>
        <ActionForm action={stop} success={t("done")} onSuccess={() => setOpen(false)} className="grid gap-4">
          <SelectField
            name="scope"
            label={t("scope")}
            options={[
              { value: "all", label: t("all") },
              { value: "outward", label: t("outward") },
            ]}
          />
          <SelectField
            name="days"
            label={t("until")}
            options={[{ value: "", label: t("untilResume") }, ...[1, 7, 30].map((days) => ({ value: String(days), label: t("days", { n: days }) }))]}
          />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">{common("cancel")}</Button>
            </DialogClose>
            <SubmitButton variant="danger"><OctagonX aria-hidden /> {t("confirm")}</SubmitButton>
          </DialogFooter>
        </ActionForm>
      </DialogContent>
    </Dialog>
  );
}

/** Shown on every page while Jooya is stopped. */
export function PausedNotice({ scope, until }: { scope?: string | null; until?: string | null }) {
  const t = useTranslations("stop");
  const f = formatter(useLocale());
  return (
    <Alert
      tone="warning"
      className="mb-5"
      title={scope === "outward" ? t("pausedOutward") : t("paused")}
      action={
        <ActionButton action={resume} size="sm" variant="outline" success={t("resumed")} confirm={{ title: t("resume"), description: t("resumeBody"), label: t("resume") }}>
          <Play aria-hidden /> {t("resume")}
        </ActionButton>
      }
    >
      {until ? t("pausedUntil", { time: f.dateTime(until) }) : t("pausedOpen")}
    </Alert>
  );
}
