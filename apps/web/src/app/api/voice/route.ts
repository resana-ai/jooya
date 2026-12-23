import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { SESSION_COOKIE } from "@/lib/constants";
import { aiEnabled } from "@/lib/copilot";
import { env } from "@/lib/env";

const LIMIT = 10 * 1024 * 1024;

function problem(status: number, code: string): Response {
  return new Response(JSON.stringify({ type: "about:blank", title: code, status, code }), {
    status,
    headers: { "Content-Type": "application/problem+json", "Cache-Control": "no-store" },
  });
}

/** A voice note for the chat, on to the API with the person's own token. Nothing is kept here. */
export async function POST(request: NextRequest) {
  if (!aiEnabled()) return problem(503, "ai-disabled");
  const origin = request.headers.get("origin");
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    if (origin ? new URL(origin).host !== host : request.headers.get("sec-fetch-site") !== "same-origin") {
      return problem(403, "cross-site");
    }
  } catch {
    return problem(403, "cross-site");
  }
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return problem(401, "sign-in");
  if (Number(request.headers.get("content-length") ?? 0) > LIMIT + 4096) return problem(413, "audio-too-large");
  const form = await request.formData();
  const file = form.get("file");
  if (!(file instanceof File) || file.size > LIMIT) return problem(413, "audio-too-large");
  const out = new FormData();
  out.set("file", file, file.name);
  out.set("locale", form.get("locale") === "en" ? "en" : "fa");
  const upstream = await fetch(`${env().API_INTERNAL_URL}/v1/chat/voice`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: out,
    cache: "no-store",
    signal: AbortSignal.timeout(110_000),
  }).catch(() => undefined);
  if (!upstream) return problem(504, "no-answer");
  return new Response(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": upstream.headers.get("content-type") ?? "application/json", "Cache-Control": "no-store" },
  });
}
