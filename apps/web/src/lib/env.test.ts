import { afterEach, beforeEach, expect, it, vi } from "vitest";

const GOOD = { ENVIRONMENT: "production", SESSION_SECRET: "x".repeat(48), APP_URL: "https://jooya.example.com", OIDC_ISSUER: "https://core.example.com" };

beforeEach(() => vi.resetModules());
afterEach(() => vi.unstubAllEnvs());

async function start(settings: Record<string, string>) {
  vi.stubEnv("OIDC_PUBLIC_ISSUER", undefined);
  vi.stubEnv("SESSION_SECRET", undefined);
  for (const [name, value] of Object.entries(settings)) vi.stubEnv(name, value);
  return (await import("./env")).env();
}

it("starts in production with a secret of its own and public addresses", async () => {
  expect((await start(GOOD)).APP_URL).toBe(GOOD.APP_URL);
});

it.each([
  ["SESSION_SECRET", "dev-only-session-secret-change-me-000000"],
  ["APP_URL", "http://localhost:3340"],
  ["OIDC_ISSUER", "http://core.localhost:8080"],
])("refuses a development %s in production", async (name, value) => {
  await expect(start({ ...GOOD, [name]: value })).rejects.toThrow(/is not/);
});

it("accepts them in development", async () => {
  expect((await start({ ENVIRONMENT: "development" })).ENVIRONMENT).toBe("development");
});
