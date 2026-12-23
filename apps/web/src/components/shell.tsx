"use client";

import { FeatureMenu } from "@/components/feature-menu";
import type { copilotContext } from "@/lib/copilot";
import { AssistantLauncher, launcherHref, useAssistantLauncher } from "./assistant-launcher";
import { PausedNotice, StopControl } from "./stop-control";
import { AppShell, type NavSection } from "@resana/ui/app-shell";
import { Avatar } from "@resana/ui/avatar";
import { Button } from "@resana/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@resana/ui/dropdown-menu";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ThemeToggle } from "@resana/ui/theme";
import {
  Building2,
  ChartNoAxesColumn,
  ClipboardCheck,
  FileText,
  Filter,
  LogOut,
  MessageCircle,
  PenLine,
  Radar,
  Search,
  Send,
  SlidersHorizontal,
  Sun,
  Target,
  UserRound,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ComponentProps, ReactNode } from "react";
import {
  CommandField,
  CommandPalette,
  copilotLabel,
} from "@/components/command-palette";
import { formatter } from "@/lib/format";
import { Link, usePathname, useRouter } from "@/i18n/navigation";

function ShellLink({ href, ...props }: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  return <Link href={href as ComponentProps<typeof Link>["href"]} {...props} />;
}

export interface Standing {
  /** Jooya knows what the person looks for. */
  onboarded: boolean;
  status: string;
  pauseScope?: string | null;
  pausedUntil?: string | null;
  /** Letters that wait for the person. */
  waiting: number;
}

/** The menu, the stop button and the notice while Jooya is stopped: the same on every page. */
export function Shell({
  brand,
  drawerBrand,
  userName,
  standing,
  copilot = null,
  copilotBase = null,
  children,
}: {
  brand: ReactNode;
  drawerBrand?: ReactNode;
  userName: string;
  standing: Standing;
  /** Core's copilot when Jooya runs with Resana Core; the command menu then also asks Resana Copilot. */
  copilot?: ReturnType<typeof copilotContext>;
  copilotBase?: string | null;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const locale = useLocale();
  const pathname = usePathname();
  const entry = copilot ?? (copilotBase ? { url: copilotBase, signedIn: true } : null);
  const assistant = useAssistantLauncher(copilot?.org);
  const router = useRouter();
  const paused = standing.status === "paused";
  const nav: NavSection[] = [
    {
      title: t("work"),
      items: [
        { href: "/today", label: t("today"), icon: <Sun /> },
        { href: "/opportunities", label: t("opportunities"), icon: <Search /> },
        {
          href: "/approvals",
          label: t("approvals"),
          icon: <ClipboardCheck />,
          badge: standing.waiting ? formatter(locale).number(standing.waiting) : undefined,
        },
        { href: "/applications", label: t("applications"), icon: <Send /> },
        { href: "/chat", label: t("chat"), icon: <MessageCircle /> },
        { href: "/reports", label: t("reports"), icon: <ChartNoAxesColumn /> },
      ],
    },
    {
      title: t("rules"),
      items: [
        { href: "/settings", label: t("criteria"), icon: <Target />, exact: true },
        { href: "/settings/searches", label: t("mySearches"), icon: <Radar /> },
        { href: "/settings/rules", label: t("ownRules"), icon: <Filter /> },
        { href: "/settings/facts", label: t("facts"), icon: <FileText /> },
        { href: "/settings/letters", label: t("letters"), icon: <PenLine /> },
        { href: "/settings/permission", label: t("permission"), icon: <SlidersHorizontal /> },
        { href: "/settings/employers", label: t("employers"), icon: <Building2 /> },
        { href: "/account", label: t("account"), icon: <UserRound /> },
      ],
    },
  ];
  const accountMenu = (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button data-jooya-account variant="ghost" size="icon">
          <span className="sr-only">{t("account")}</span>
          <span aria-hidden>
            <Avatar name={userName} size="sm" />
          </span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent collisionPadding={8} className="max-w-[min(22rem,calc(100vw-1.5rem))]">
        <DropdownMenuLabel dir="auto" className="whitespace-normal wrap-anywhere">{userName}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        <form action="/api/auth/logout" method="post">
          <DropdownMenuItem asChild>
            <button type="submit" className="min-h-[44px] w-full">
              <LogOut /> {t("signOut")}
            </button>
          </DropdownMenuItem>
        </form>
      </DropdownMenuContent>
    </DropdownMenu>
  );
  const pages = nav.flatMap((section) => section.items.map((item) => ({ href: item.href, label: item.label })));
  return (
    <>
      <AppShell
        brand={brand}
        drawerBrand={
          <>
            {drawerBrand}
            {accountMenu}
          </>
        }
        nav={nav}
        pathname={pathname}
        linkComponent={ShellLink}
        navLabel={t("navigation")}
        topbarStart={<CommandField locale={locale} copilot={Boolean(copilot)} product="jooya" pathname={pathname} />}
        copilot={
          entry
            ? {
                href: launcherHref(entry, locale, pathname),
                label: copilotLabel(locale),
                onOpen: assistant.open,
              }
            : undefined
        }
        topbarEnd={
          <>
            {standing.onboarded && !paused ? <StopControl /> : null}
            <CommandField locale={locale} copilot={Boolean(copilot)} compact />
            <FeatureMenu />
            <LocaleSwitcher
              options={[
                { locale: "fa", href: pathname === "/" ? "/" : pathname },
                { locale: "en", href: `/en${pathname === "/" ? "" : pathname}` },
              ]}
            />
            <ThemeToggle />
            {accountMenu}
          </>
        }
      >
        {paused ? <PausedNotice scope={standing.pauseScope} until={standing.pausedUntil} /> : null}
        {children}
      </AppShell>
      {entry ? <AssistantLauncher {...assistant} context={entry} locale={locale} pathname={pathname} /> : null}
      <CommandPalette
        url={copilot?.url ?? null}
        org={copilot?.org ?? null}
        product="jooya"
        pathname={pathname}
        locale={locale}
        links={pages}
        onNavigate={(href) => router.push(href as Parameters<typeof router.push>[0])}
      />
    </>
  );
}
