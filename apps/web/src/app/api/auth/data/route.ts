import { type NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { clearSession, revokeRefresh } from "../end-session";

function empty(status: number) {
  return new NextResponse(null, { status, headers: { "Cache-Control": "no-store" } });
}

/** A server action on /account cannot receive the path-restricted refresh cookie. */
export async function DELETE(request: NextRequest) {
  const { APP_URL, API_INTERNAL_URL } = env();
  if (request.headers.get("origin") !== new URL(APP_URL).origin || request.headers.get("x-jooya-confirm") !== "erase") {
    return empty(403);
  }
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return empty(401);
  const erased = await fetch(`${API_INTERNAL_URL}/v1/me`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(25_000),
  }).catch(() => undefined);
  if (!erased) return empty(504);
  if (!erased.ok) return empty(erased.status);
  await revokeRefresh(request);
  return clearSession(empty(204));
}
