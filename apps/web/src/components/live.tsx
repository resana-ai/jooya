"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { clockParts } from "@/lib/view";

/** Reloads the page's data now and then, while something is on its way out. */
export function Refresh({ seconds = 5 }: { seconds?: number }) {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => router.refresh(), seconds * 1000);
    return () => clearInterval(timer);
  }, [router, seconds]);
  return null;
}

/** The time left to call an application back; then the page reloads and shows that it was sent. */
export function Countdown({ until }: { until: string }) {
  const t = useTranslations("applications");
  const locale = useLocale();
  const router = useRouter();
  const [left, setLeft] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => {
      const milliseconds = Date.parse(until) - Date.now();
      setLeft(Math.max(0, milliseconds));
      if (milliseconds <= 0) {
        clearInterval(timer);
        router.refresh();
      }
    };
    const timer = setInterval(tick, 1000);
    tick();
    return () => clearInterval(timer);
  }, [until, router]);
  if (left === null) return <span className="inline-block h-5" />;
  if (left === 0) return <span role="status">{t("windowOver")}</span>;
  const { value, hours } = clockParts(left);
  const shown = locale === "fa" ? value.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]!) : value;
  return <span className="tabular-nums">{t(hours ? "hoursLeft" : "minutesLeft", { time: shown })}</span>;
}
