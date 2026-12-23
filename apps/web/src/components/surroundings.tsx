import { ArrowUpRight, Building2, MessagesSquare } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { api } from "@/lib/api/client";
import { formatter } from "@/lib/format";
import { Facts, Section } from "./parts";

function Out({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-6 items-center gap-1.5 justify-self-start text-sm underline underline-offset-4">
      {children} <ArrowUpRight aria-hidden className="size-4 rtl:-scale-x-100" />
    </a>
  );
}

/** What Shafaf publishes about the employer and the pay, and where to practise in Sohbat. Without them nothing is shown. */
export async function Surroundings({ id }: { id: string }) {
  const { data } = await (await api()).GET("/v1/opportunities/{opp_id}/surroundings", { params: { path: { opp_id: id } } });
  if (!data || (!data.shafaf_url && !data.practice_url)) return null;
  const t = await getTranslations("surroundings");
  const f = formatter(await getLocale());
  const fa = f.locale === "fa";
  const { employer, pay } = data;
  const people = (range: string | null | undefined) => (range ? f.digits(fa ? range.replace(/^(\d+)-(\d+)$/, "$1 تا $2").replace(/^(\d+)\+$/, "بیش از $1") : range) : "—");
  const stars = (value: number | null | undefined) => (value == null ? "—" : t("stars", { n: value }));
  return (
    <>
      {data.shafaf_url ? (
        <Section icon={<Building2 aria-hidden />} title={t("title")} description={t("source")}>
          {employer ? (
            <>
              <Facts
                items={[
                  [t("rating"), stars(employer.rating)],
                  [t("reviews"), people(employer.reviews)],
                  [t("payOnTime"), stars(employer.pay_on_time)],
                  [t("interviews"), people(employer.interviews)],
                ]}
              />
              <Out href={employer.url}>{t("readReviews")}</Out>
            </>
          ) : (
            <p className="text-sm text-muted">{t("noEmployer")}</p>
          )}
          {pay ? (
            <>
              <Facts
                items={[
                  [t("pay", { role: (fa ? pay.role : pay.role_en) ?? pay.role }), t("range", { from: f.money(pay.low), to: f.money(pay.high) })],
                  [t("people"), people(pay.people)],
                  [t("published"), f.date(pay.published_at)],
                ]}
              />
              <Out href={pay.url}>{t("seePay")}</Out>
            </>
          ) : (
            <p className="text-sm text-muted">{t("noPay")}</p>
          )}
        </Section>
      ) : null}
      {data.practice_url ? (
        <Section icon={<MessagesSquare aria-hidden />} title={t("practice")} description={t("practiceBody")}>
          <Out href={data.practice_url}>{t("practiceOpen")}</Out>
        </Section>
      ) : null}
    </>
  );
}
