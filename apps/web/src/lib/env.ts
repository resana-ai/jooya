import "server-only";
import { z } from "zod";

/** Server-side configuration, validated once. Values come from the Helm ConfigMap / ExternalSecret. */

const DEV_SECRET = "dev-only-session-secret-change-me-000000";

/** An address other people can reach over https. */
const isPublic = (address: string) => {
  const { protocol, hostname } = new URL(address);
  return protocol === "https:" && !/(^|\.)localhost$|^127\./.test(hostname);
};

const schema = z.object({
  /** `production` in the image. It refuses the development values below. */
  ENVIRONMENT: z.string().default("development"),
  /** Where this server reaches jooya-api inside the cluster or the compose network. */
  API_INTERNAL_URL: z.url().default("http://localhost:9340"),
  /** This app's public address (the OIDC redirect and cookie security follow it). */
  APP_URL: z.url().default("http://localhost:3340"),
  /** Resana Core's issuer: sign-in discovery and token verification. */
  OIDC_ISSUER: z.url().default("http://localhost:8080"),
  /** Issuer as the browser sees it, when it differs from the in-cluster address (local compose). */
  OIDC_PUBLIC_ISSUER: z.url().optional(),
  /** The public PKCE client this app is registered as in Core. */
  OIDC_CLIENT_ID: z.string().default("jooya-web"),
  /** Only for a confidential client; the registered clients are public. */
  OIDC_CLIENT_SECRET: z.string().optional(),
  /** Scopes the sign-in asks Core for: everything this app does, and nothing else. */
  OIDC_SCOPES: z
    .string()
    .default(
      "openid profile email offline_access jooya.opportunities:read jooya.opportunities:write jooya.applications:read jooya.applications:write jooya.approvals:read jooya.approvals:write jooya.chat:write jooya.control:write jooya.autonomy:write jooya.settings:read jooya.settings:write core.me:read core.apply:write core.ai:use core.agents:write core.approvals:write",
    ),
  /** Signs the short-lived cookies of a login in flight; at least 32 characters, from Vault. */
  SESSION_SECRET: z.string().min(32).default(DEV_SECRET),
}).superRefine((value, context) => {
  if (value.ENVIRONMENT !== "production") return;
  const refuse = (name: string, message: string) => context.addIssue({ code: "custom", path: [name], message });
  if (value.SESSION_SECRET === DEV_SECRET) refuse("SESSION_SECRET", "is not set");
  if (!isPublic(value.APP_URL)) refuse("APP_URL", "is not a public https address");
  if (!isPublic(value.OIDC_PUBLIC_ISSUER ?? value.OIDC_ISSUER)) refuse("OIDC_PUBLIC_ISSUER", "is not a public https address");
});

export type Env = z.infer<typeof schema>;

let cached: Env | undefined;

export function env(): Env {
  cached ??= schema.parse(process.env);
  return cached;
}
