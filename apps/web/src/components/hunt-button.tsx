"use client";

import type { ButtonProps } from "@resana/ui/button";
import { Radar } from "lucide-react";
import { useTranslations } from "next-intl";
import { hunt } from "@/lib/mutations";
import { ActionForm, SubmitButton } from "./action-form";
import { Working } from "./working";

/** Looks through the openings now; the result is a message and the refreshed list. */
export function HuntButton({ variant = "primary", disabled, search }: Pick<ButtonProps, "variant" | "disabled"> & { search?: string }) {
  const t = useTranslations("opportunities");
  return (
    <ActionForm action={hunt} className="grid justify-items-start gap-1">
      {search ? <input type="hidden" name="search" value={search} /> : null}
      <SubmitButton variant={variant} disabled={disabled}>
        <Radar aria-hidden /> {t("hunt")}
      </SubmitButton>
      <Working />
    </ActionForm>
  );
}
