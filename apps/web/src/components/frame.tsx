import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { Button } from "@resana/ui/button";
import { ThemeToggle } from "@resana/ui/theme";
import { getLocale, getTranslations } from "next-intl/server";
import { connection } from "next/server";
import { Suspense, type ReactNode } from "react";
import { copilotContext, copilotUrl } from "@/lib/copilot";
import type { Me } from "@/lib/session";
import { AppLink } from "./app-link";
import { PublicAssistant } from "./assistant-launcher";
import { Brand } from "./brand";
import { FeatureMenu } from "./feature-menu";
import { Shell } from "./shell";

export function PersonShell({ me, children }: { me: Me; children: ReactNode }) {
  const org = me.orgs?.find((o) => o.id === me.org_id);
  return (
    <Shell
      brand={<Brand org={org?.name} />}
      drawerBrand={<Brand org={org?.name} />}
      userName={me.name}
      standing={{ onboarded: me.onboarded, status: me.status, pauseScope: me.pause_scope, pausedUntil: me.paused_until, waiting: me.pending_cards }}
      copilot={copilotContext(me.org_id, me.orgs)}
      copilotBase={copilotUrl()}
    >
      {children}
    </Shell>
  );
}

// The same image can be deployed standalone or connected to a different Core.
async function ConnectedAssistant({ locale }: { locale: string }) {
  await connection();
  const endpoint = copilotUrl();
  return endpoint ? <PublicAssistant url={endpoint} locale={locale} /> : null;
}

/** The header of pages that need no account. */
export async function PublicHeader({ path = "" }: { path?: string }) {
  const [t, locale] = await Promise.all([getTranslations("common"), getLocale()]);
  return (
    <header className="landing-top">
      <AppLink href="/" className="flex items-center gap-3">
        <Brand />
      </AppLink>
      <FeatureMenu />
      <div className="flex items-center gap-2">
        <Suspense fallback={null}>
          <ConnectedAssistant locale={locale} />
        </Suspense>
        <LocaleSwitcher
          options={[
            { locale: "fa", href: path || "/" },
            { locale: "en", href: `/en${path}` },
          ]}
        />
        <ThemeToggle />
        <Button asChild size="sm" variant="outline">
          {/* a full page load: the route handler goes to Resana's sign-in page */}
          <a href={locale === "en" ? "/api/auth/login?returnTo=/en/today" : "/api/auth/login?returnTo=/today"} aria-label={t("signIn")}>
            <span className="sm:hidden">{t("signInShort")}</span>
            <span className="hidden sm:inline">{t("signIn")}</span>
          </a>
        </Button>
      </div>
    </header>
  );
}
