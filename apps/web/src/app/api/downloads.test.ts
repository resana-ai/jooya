// @vitest-environment node
import { NextRequest } from "next/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { applicationResume } from "@/lib/api/application-resume";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { GET as personal } from "./export/route";
import { GET as resume } from "./resume/route";

const cookies = new Map<string, { value: string }>();
const transport = vi.fn<(url: URL, init: RequestInit) => Promise<Response>>();
const api = "http://127.0.0.1:9340";
const core = "http://127.0.0.1:8080";
const version = { id: "resume_2", filename: "ویرایش.pdf", created_at: "2026-02-02T11:05:10+03:30" };
const download = (query = "") => resume(new NextRequest("https://jooya.example.test/api/resume" + query));
vi.mock("next/headers", () => ({ cookies: async () => cookies }));
vi.mock("next-intl/server", () => ({ getLocale: async () => "fa" }));

beforeEach(() => {
  cookies.set(SESSION_COOKIE, { value: "member" });
  cookies.set(ORG_COOKIE, { value: "team" });
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
  vi.stubEnv("ENVIRONMENT", "development");
  vi.stubEnv("API_INTERNAL_URL", api);
  vi.stubEnv("OIDC_ISSUER", core);
  vi.stubEnv("SESSION_SECRET", "private test value ".repeat(3));
});
afterEach(() => {
  cookies.clear();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it("exports personal applications independently of the current workspace", async () => {
  const body = { submissions: [{ title: "دبیر", state: "sent" }] };
  transport.mockResolvedValue(Response.json(body));
  const response = await personal();
  expect(response.headers.get("Content-Disposition")).toBe('attachment; filename="jooya-data.json"');
  expect(response.headers.get("Cache-Control")).toBe("no-store");
  expect(await response.json()).toEqual(body);
  expect(transport).toHaveBeenCalledOnce();
  const [url, init] = transport.mock.calls[0]!;
  expect(url.href).toBe(api + "/v1/me/export");
  const headers = new Headers(init.headers);
  expect(headers.get("Authorization")).toBe("Bearer member");
  expect(headers.has("X-Resana-Org")).toBe(false);
  expect(headers.get("Accept-Language")).toBe("fa");
});

it("resolves the current résumé or the exact version used in a submission only on demand", async () => {
  const application = "00000000-0000-4000-8000-000000000001";
  expect((await download("?application=incomplete")).status).toBe(404);
  expect(transport).not.toHaveBeenCalled();
  const current = "https://files.example.test/current.pdf";
  const submitted = "https://files.example.test/submitted.pdf";
  transport.mockResolvedValueOnce(Response.json({ url: current }))
    .mockResolvedValueOnce(Response.json({ url: submitted }));
  const now = await download();
  const then = await download("?application=" + application);
  expect(now.headers.get("Location")).toBe(current);
  expect(then.headers.get("Location")).toBe(submitted);
  expect(then.headers.get("Cache-Control")).toBe("no-store");
  expect(transport.mock.calls.map(([url]) => url.pathname)).toEqual([
    "/v1/resume/file", "/v1/submissions/" + application + "/resume",
  ]);
});

it("propagates an unavailable file or export without an attachment or a redirect", async () => {
  transport.mockResolvedValueOnce(Response.json({}, { status: 404 }))
    .mockRejectedValueOnce(new Error("no connection"));
  const missing = await download();
  expect(missing.status).toBe(404);
  expect(missing.headers.has("Location")).toBe(false);
  const offline = await personal();
  expect(offline.status).toBe(504);
  expect(offline.headers.has("Content-Disposition")).toBe(false);
});

it("keeps a missing file distinct from an unverified version when preparing an application", async () => {
  transport.mockResolvedValueOnce(Response.json({ resume: version }))
    .mockResolvedValueOnce(Response.json({ resume: null }))
    .mockResolvedValueOnce(Response.json({ resume: { ...version, created_at: "yesterday" } }))
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
    .mockRejectedValueOnce(new Error("disconnected"));
  expect(await applicationResume()).toEqual(version);
  expect(await applicationResume()).toBeNull();
  for (let n = 0; n < 3; n++) expect(await applicationResume()).toBeUndefined();
  cookies.delete(SESSION_COOKIE);
  expect(await applicationResume()).toBeUndefined();
  expect(transport).toHaveBeenCalledTimes(5);
  for (const [url, init] of transport.mock.calls) {
    expect(url.href).toBe(core + "/platform/v1/me/application-resume");
    expect(init).toMatchObject({ redirect: "error", cache: "no-store" });
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer member");
    expect(new Headers(init.headers).has("X-Resana-Org")).toBe(false);
  }
});
