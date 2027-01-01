import {
  formatDate,
  formatDateTime,
  formatNumber,
  formatPercent,
  formatTime,
  type Locale,
  localizeDigits,
} from "@resana/ui/format";

/** One object with every display formatter for a locale (Persian digits, Jalali dates, Toman). */
export function formatter(locale: string) {
  const l: Locale = locale === "en" ? "en" : "fa";
  return {
    locale: l,
    number: (value: number) => formatNumber(value, l),
    percent: (ratio: number | null | undefined, digits = 0) => (ratio == null ? "—" : formatPercent(ratio, l, digits)),
    /** Keep the final rial visible, including for a saved pay rule. */
    money: (money: { amount: number } | number | null | undefined) =>
      money == null ? "—" : `${formatNumber((typeof money === "number" ? money : money.amount) / 10, l)} ${l === "fa" ? "تومان" : "Toman"}`,
    date: (iso: string | null | undefined) => (iso ? formatDate(iso, l) : "—"),
    dateTime: (iso: string | null | undefined) => (iso ? formatDateTime(iso, l) : "—"),
    time: (iso: string | null | undefined) => (iso ? formatTime(iso, l) : "—"),
    /** "سه‌شنبه ۱۲ تیر" */
    day: (iso: string) =>
      new Intl.DateTimeFormat(l === "fa" ? "fa-IR" : "en-GB", {
        weekday: "long",
        day: "numeric",
        month: "long",
        timeZone: "Asia/Tehran",
      }).format(new Date(iso)),
    /** "وقت ایران" for Asia/Tehran */
    zone: (zone: string) =>
      new Intl.DateTimeFormat(l === "fa" ? "fa-IR" : "en-GB", { timeZone: zone, timeZoneName: "longGeneric" })
        .formatToParts(new Date())
        .find((part) => part.type === "timeZoneName")?.value ?? zone,
    digits: (value: string | number) => localizeDigits(value, l),
    /** A short list on one line, with the comma of the language. */
    list: (items: readonly (string | null | undefined)[]) =>
      [...new Set(items.filter((item): item is string => Boolean(item)))].join(l === "fa" ? "، " : ", "),
  };
}

export type Formatter = ReturnType<typeof formatter>;
