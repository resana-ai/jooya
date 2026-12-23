"use client";

import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { DatePicker } from "@resana/ui/date-picker";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { type ComponentProps, type ReactNode, useState } from "react";
import { latin } from "@/lib/form";
import { formatter } from "@/lib/format";
import { useFieldError } from "./action-form";

type Base = { label: ReactNode; hint?: ReactNode; name: string; field?: string; className?: string };

/** A labelled input that shows what the API rejected; `field` is the API's name when it differs. */
export function TextField({ label, hint, field, className, ...props }: Base & Omit<ComponentProps<typeof Input>, "name" | "className">) {
  const error = useFieldError(field ?? props.name);
  return (
    <Field label={label} hint={hint} error={error} required={props.required} className={className}>
      <Input {...props} />
    </Field>
  );
}

/** A whole number in the digits of the page. The browser's own number field writes Latin digits on a Persian page. */
export function NumberField({ min, max, defaultValue, ...props }: Omit<ComponentProps<typeof TextField>, "min" | "max" | "defaultValue" | "type"> & { min: number; max: number; defaultValue?: number | string | null }) {
  const t = useTranslations("common");
  const f = formatter(useLocale());
  return (
    <TextField
      {...props}
      inputMode="numeric"
      maxLength={String(max).length + 1}
      defaultValue={defaultValue == null ? "" : f.digits(defaultValue)}
      onInput={(event) => {
        const field = event.currentTarget;
        const value = latin(field.value);
        const good = value === "" || (/^\d+$/.test(value) && Number(value) >= min && Number(value) <= max);
        field.setCustomValidity(good ? "" : t("between", { min: f.number(min), max: f.number(max) }));
      }}
    />
  );
}

export function AreaField({ label, hint, field, className, ...props }: Base & Omit<ComponentProps<typeof Textarea>, "name" | "className">) {
  const error = useFieldError(field ?? props.name);
  return (
    <Field label={label} hint={hint} error={error} required={props.required} className={className}>
      <Textarea {...props} />
    </Field>
  );
}

export function SelectField({
  label,
  hint,
  field,
  className,
  options,
  ...props
}: Base & Omit<ComponentProps<typeof NativeSelect>, "name" | "className" | "children"> & { options: { value: string; label: string }[] }) {
  const error = useFieldError(field ?? props.name);
  return (
    <Field label={label} hint={hint} error={error} required={props.required} className={className}>
      <NativeSelect {...props}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </NativeSelect>
    </Field>
  );
}

const quarters = Array.from({ length: 96 }, (_, i) => `${String(Math.floor(i / 4)).padStart(2, "0")}:${String((i % 4) * 15).padStart(2, "0")}`);

/** A time of day in 24 hours, with the digits of the page's language. The browser's own field follows the device instead. */
export function TimeSelect({ defaultValue = "", ...props }: Omit<ComponentProps<typeof NativeSelect>, "children" | "defaultValue"> & { defaultValue?: string }) {
  const fa = useLocale() === "fa";
  const value = defaultValue.slice(0, 5);
  const times = value && !quarters.includes(value) ? [...quarters, value].sort() : quarters;
  return (
    <NativeSelect {...props} defaultValue={value}>
      {!value && <option value="" />}
      {times.map((time) => (
        <option key={time} value={time}>
          {fa ? time.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]!) : time}
        </option>
      ))}
    </NativeSelect>
  );
}

export function TimeField({ label, hint, field, className, ...props }: Base & Omit<ComponentProps<typeof TimeSelect>, "name" | "className">) {
  const error = useFieldError(field ?? props.name);
  return (
    <Field label={label} hint={hint} error={error} required={props.required} className={className}>
      <TimeSelect {...props} />
    </Field>
  );
}

/** A Jalali (or Gregorian, in English) date sent with the form as an ISO date. */
export function DateField({ label, hint, name, field, className, defaultValue = null }: Base & { defaultValue?: string | null }) {
  const [value, setValue] = useState<string | null>(defaultValue);
  const error = useFieldError(field ?? name);
  return (
    <Field label={label} hint={hint} error={error} className={className}>
      <DatePicker name={name} value={value} onChange={setValue} />
    </Field>
  );
}
