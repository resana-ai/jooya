import "server-only";
import { cookies } from "next/headers";
import { z } from "zod";
import { SESSION_COOKIE } from "../constants";
import { env } from "../env";

const response = z.object({
  resume: z.object({
    id: z.string().regex(/^[A-Za-z0-9_-]{1,80}$/),
    filename: z.string().min(1),
    created_at: z.iso.datetime({ offset: true }),
  }).nullable(),
});

/** A null file is a verified absence. Undefined means the version could not be checked. */
export async function applicationResume() {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return undefined;
  try {
    const result = await fetch(new URL("/platform/v1/me/application-resume", env().OIDC_ISSUER), {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    });
    if (!result.ok) return undefined;
    return response.parse(await result.json()).resume;
  } catch {
    return undefined;
  }
}
