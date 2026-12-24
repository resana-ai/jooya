import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { getLocale } from "next-intl/server";
import { cache } from "react";
import { getPathname } from "@/i18n/navigation";
import { api } from "./api/client";
import { SESSION_COOKIE } from "./constants";

/** The signed-in person and where they stand with Jooya, or null if nobody is signed in or the session is gone. */
export const getMe = cache(async () => {
  if (!(await cookies()).has(SESSION_COOKIE)) return null;
  const { data, response } = await (await api()).GET("/v1/me");
  if (response.status === 401) return null;
  if (!data) throw new Error(`Could not load the current person (${response.status})`);
  return data;
});

export type Me = NonNullable<Awaited<ReturnType<typeof getMe>>>;

/** For pages that only make sense once Jooya knows what the person looks for. */
export async function withProfile(): Promise<Me> {
  const me = await getMe();
  if (!me) redirect("/api/auth/refresh");
  if (!me.onboarded) redirect(getPathname({ href: "/start" as "/", locale: await getLocale() }));
  return me;
}
