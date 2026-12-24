"use server";

import { cookies } from "next/headers";
import { getTranslations } from "next-intl/server";
import type { ActionResult } from "./action-result";
import { ORG_COOKIE } from "./constants";
import { env } from "./env";
import { getMe } from "./session";

/** The account and the assistant use the same workspace, rechecked on every switch. */
export async function chooseWorkspace(form: FormData): Promise<ActionResult> {
  const choice = form.get("org_id");
  const me = await getMe();
  if (
    typeof choice !== "string" ||
    !/^org_[a-zA-Z0-9_-]{1,60}$/.test(choice) ||
    !me?.orgs?.some((org) => org.id === choice)
  ) {
    const t = await getTranslations("account");
    return { ok: false, error: { status: 403, title: t("workspaceUnavailable") } };
  }
  (await cookies()).set(ORG_COOKIE, choice, {
    httpOnly: true,
    secure: env().APP_URL.startsWith("https://"),
    sameSite: "lax",
    path: "/",
    maxAge: 365 * 86400,
  });
  return { ok: true };
}
