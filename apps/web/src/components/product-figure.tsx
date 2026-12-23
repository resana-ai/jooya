"use client";

import { IsoFigure, type IsoStep } from "@resana/ui/iso";
import { renderScene, VIEW } from "@resana/ui/iso/engine";
import {
  ArrowLeft,
  Building2,
  ChartNoAxesColumn,
  ClipboardCheck,
  FileText,
  Hourglass,
  Inbox,
  ListChecks,
  MessageCircle,
  Mic,
  Radar,
  Search,
  Send,
  ShieldBan,
  SlidersHorizontal,
  UserRound,
} from "lucide-react";
import { useLocale } from "next-intl";
import type { ComponentProps } from "react";
import { Link } from "@/i18n/navigation";
import { type SceneName, scenes } from "./scenes";

type Text = readonly [en: string, fa: string];
type Entry = { id: string; icon: IsoStep["icon"]; label: Text; description: Text; href: string };

const none: Text = ["", ""];
const entry = (id: string, icon: Entry["icon"], label: Text, href: string, description: Text = none): Entry => ({ id, icon, label, description, href });

const entries: Record<SceneName, readonly Entry[]> = {
  home: [
    entry("find", Search, ["Find", "پیدا کردن"], "/opportunities", ["Find openings on Resana that match your search.", "جویا فرصت‌های رسانا را با کاری که می‌خواهید مقایسه می‌کند."]),
    entry("agent", FileText, ["Prepare", "آماده کردن"], "/today", ["Get a cover letter based on your skills and experience.", "بر اساس مهارت‌ها و سوابقتان پیش‌نویس نامه بگیرید."]),
    entry("approve", ClipboardCheck, ["Approve", "تأیید"], "/approvals", ["Review and edit the letter before you approve it.", "نامه را می‌خوانید، تغییر می‌دهید و تصمیم می‌گیرید."]),
    entry("send", Send, ["Send", "ارسال"], "/applications", ["Schedule delivery and cancel any time before the application is sent.", "زمان ارسال را مشخص کنید. تا پیش از ارسال فرصت دارید درخواست را لغو کنید."]),
  ],
  today: [
    entry("agent", MessageCircle, ["Talk to Jooya", "گفت‌وگو با جویا"], "/chat"),
    entry("waiting", ClipboardCheck, ["Waiting for you", "منتظر شما"], "/approvals"),
    entry("limits", SlidersHorizontal, ["Limits", "محدودیت‌ها"], "/settings/permission"),
    entry("stop", Hourglass, ["Applications", "درخواست‌ها"], "/applications"),
  ],
  opportunities: [
    entry("score", Radar, ["What you look for", "کار دلخواه من"], "/settings"),
    entry("kept", ClipboardCheck, ["Letters", "نامه‌ها"], "/approvals"),
    entry("postings", MessageCircle, ["Ask Jooya", "پرسیدن از جویا"], "/chat"),
    entry("blocked", ShieldBan, ["Blocked employers", "کارفرماهای مسدود"], "/settings/employers"),
  ],
  approvals: [
    entry("letter", FileText, ["What Jooya may say", "دربارهٔ من"], "/settings/facts"),
    entry("decide", SlidersHorizontal, ["Limits", "محدودیت‌ها"], "/settings/permission"),
    entry("recipient", Send, ["Applications", "درخواست‌ها"], "/applications"),
  ],
  applications: [
    entry("waiting", ClipboardCheck, ["Waiting for approval", "منتظر تأیید"], "/approvals", ["Review each letter and its attachments before sending.", "پیش از ارسال، متن نامه و پیوست‌های آن را بازبینی کنید."]),
    entry("sent", Search, ["Openings", "فرصت‌ها"], "/opportunities", ["Compare other openings with your skills and preferences.", "فرصت‌های دیگر را با مهارت‌ها و اولویت‌هایتان بسنجید."]),
    entry("answers", ChartNoAxesColumn, ["Weekly report", "گزارش هفتگی"], "/reports", ["See which applications received a reply this week.", "پاسخ‌های این هفته به درخواست‌هایتان را ببینید."]),
    entry("employer", ShieldBan, ["Blocked employers", "کارفرماهای مسدود"], "/settings/employers", ["Choose which employers to exclude from future applications.", "کارفرماهایی را که نمی‌خواهید برایشان درخواست بفرستید مشخص کنید."]),
  ],
  chat: [
    entry("you", UserRound, ["About you", "دربارهٔ من"], "/settings/facts"),
    entry("talk", Search, ["Openings", "فرصت‌ها"], "/opportunities"),
    entry("agent", Inbox, ["Today", "امروز"], "/today"),
    entry("voice", Mic, ["Letters", "نامه‌ها"], "/approvals"),
  ],
  settings: [
    entry("criteria", SlidersHorizontal, ["What you look for", "کار دلخواه من"], "/settings"),
    entry("facts", FileText, ["About you", "دربارهٔ من"], "/settings/facts"),
    entry("limit", ListChecks, ["Limits", "محدودیت‌ها"], "/settings/permission"),
    entry("blocked", ShieldBan, ["Blocked employers", "کارفرماهای مسدود"], "/settings/employers"),
  ],
  reports: [
    entry("week", Search, ["Openings", "فرصت‌ها"], "/opportunities"),
    entry("applications", Building2, ["Applications", "درخواست‌ها"], "/applications"),
    entry("notes", SlidersHorizontal, ["What you look for", "کار دلخواه من"], "/settings"),
  ],
};

/** The scene of a section. Its pieces answer to the pointer; its buttons lead to the pages they show. */
export function ProductFigure({ panel = false, scene = "home" }: { panel?: boolean; scene?: SceneName }) {
  const fa = useLocale() === "fa";
  const pick = (text: Text) => text[fa ? 1 : 0];
  return (
    <IsoFigure
      scene={scenes[scene]}
      size={panel ? "panel" : "hero"}
      label={fa ? "تصویر تعاملی" : "Interactive picture"}
      steps={entries[scene].map((entry) => ({
        ...entry,
        label: pick(entry.label),
        description: pick(entry.description),
      }))}
      renderLink={(step) => (
        <Link className="product-step" href={step.href as ComponentProps<typeof Link>["href"]}>
          <step.icon aria-hidden className="size-4" />
          {step.label}
          <ArrowLeft aria-hidden className="size-4 ltr:rotate-180" />
        </Link>
      )}
    />
  );
}

/** The same scene as a still picture. */
export function ProductScene({ className = "", scene = "home" }: { className?: string; scene?: SceneName }) {
  return <svg aria-hidden className={`iso-scene ${className}`} viewBox={`0 0 ${VIEW[0]} ${VIEW[1]}`} dangerouslySetInnerHTML={{ __html: renderScene(scenes[scene]) }} />;
}
