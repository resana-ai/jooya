import { type NextRequest, NextResponse } from "next/server";
import { env } from "@/lib/env";
import { discover, publicUrl } from "@/lib/oidc";
import { clearSession, PATIENCE, revokeRefresh } from "../end-session";

export async function POST(request: NextRequest) {
  const { APP_URL } = env();
  const later = new Promise<undefined>((done) => setTimeout(done, PATIENCE));
  const [found] = await Promise.all([
    Promise.race([discover().catch(() => undefined), later]),
    revokeRefresh(request),
  ]);
  const target = found?.end_session_endpoint
    ? `${publicUrl(found.end_session_endpoint)}?post_logout_redirect_uri=${encodeURIComponent(APP_URL)}`
    : APP_URL;
  return clearSession(NextResponse.redirect(target, { status: 303 }));
}
