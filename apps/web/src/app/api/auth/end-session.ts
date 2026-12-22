import type { NextRequest, NextResponse } from "next/server";
import { OIDC_COOKIE, ORG_COOKIE, REFRESH_COOKIE, RENEWED_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { endRenewal } from "@/lib/renewal";

export const PATIENCE = 3_000;

/** Only requests under /api/auth receive the refresh cookie. Always end local access, even if Core is down. */
export async function revokeRefresh(request: NextRequest) {
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (!refresh) return;
  await endRenewal(refresh).catch(() => undefined);
  const { OIDC_CLIENT_ID, OIDC_CLIENT_SECRET, OIDC_ISSUER } = env();
  const body = new URLSearchParams({ token: refresh, token_type_hint: "refresh_token", client_id: OIDC_CLIENT_ID });
  if (OIDC_CLIENT_SECRET) body.set("client_secret", OIDC_CLIENT_SECRET);
  await fetch(`${OIDC_ISSUER}/oauth/revoke`, {
    method: "POST",
    body,
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(PATIENCE),
  }).catch(() => undefined);
}

export function clearSession(response: NextResponse) {
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(ORG_COOKIE);
  for (const name of [REFRESH_COOKIE, RENEWED_COOKIE, OIDC_COOKIE]) {
    response.cookies.delete({ name, path: "/api/auth" });
  }
  return response;
}
