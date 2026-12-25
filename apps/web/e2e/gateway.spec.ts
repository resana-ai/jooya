import { createHash, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";
import { CORE, submit } from "./support";

/**
 * Jooya's tools through Core's MCP gateway, the way any assistant meets them: it registers at Core, the person allows it,
 * and Core calls Jooya on their behalf. The gateway serves members of an organization that installed Jooya, so this needs the
 * account in EMPLOYER_EMAIL, EMPLOYER_PASSWORD and EMPLOYER_ORG.
 */
const { EMPLOYER_EMAIL, EMPLOYER_PASSWORD, EMPLOYER_ORG } = process.env;
const SCOPE = "openid profile jooya.opportunities:read jooya.applications:read jooya.chat:write jooya.control:write";
const BACK = "http://127.0.0.1:3399/callback";

test.describe.configure({ mode: "serial" });
test.skip(!EMPLOYER_EMAIL, "needs a member of an organization with Jooya");

let page: Page;
let token = "";
test.afterAll(async () => page?.context().close());

async function rpc(method: string, params: object = {}) {
  const answer = await fetch(`${CORE}/mcp`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json, text/event-stream",
      "Content-Type": "application/json",
      "MCP-Protocol-Version": "2025-06-18",
      "X-Resana-Org": EMPLOYER_ORG!,
    },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  expect(answer.status).toBe(200);
  return (await answer.json()).result;
}

async function call(name: string, args: object = {}) {
  const result = await rpc("tools/call", { name: `jooya.${name}`, arguments: args });
  expect(result.isError, JSON.stringify(result).slice(0, 400)).toBeFalsy();
  return result.structuredContent ?? JSON.parse(result.content[0].text);
}

test("a member uses Jooya and allows an assistant", async ({ browser }) => {
  page = await (await browser.newContext({ locale: "fa-IR", timezoneId: "Asia/Tehran" })).newPage();
  await page.goto("/api/auth/login?returnTo=%2Ftoday");
  await page.locator("#email").fill(EMPLOYER_EMAIL!);
  await page.locator('input[type="password"]').first().fill(EMPLOYER_PASSWORD!);
  await page.locator('form:has(input[type="password"]) button[type="submit"]').first().click();
  await page.waitForURL(/\/(today|start)$/);
  if (page.url().endsWith("/start")) {
    await page.locator('[name="target_roles"]').fill("برنامه‌نویس پایتون");
    await page.locator('[name="skills"]').fill("پایتون، جنگو");
    await submit(page, "target_roles");
    await page.waitForURL("**/today");
  }

  const server = await fetch(`${CORE}/.well-known/oauth-authorization-server`).then((r) => r.json());
  const client = await fetch(server.registration_endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_name: "Jooya gateway test", redirect_uris: [BACK], grant_types: ["authorization_code"], response_types: ["code"], token_endpoint_auth_method: "none", scope: SCOPE }),
  }).then((r) => r.json());
  expect(client.client_id, JSON.stringify(client)).toBeTruthy();
  const verifier = randomBytes(48).toString("base64url");
  const ask = new URL(server.authorization_endpoint);
  ask.search = new URLSearchParams({
    response_type: "code",
    client_id: client.client_id,
    redirect_uri: BACK,
    scope: SCOPE,
    state: "s",
    resource: `${CORE}/mcp`,
    code_challenge: createHash("sha256").update(verifier).digest("base64url"),
    code_challenge_method: "S256",
  }).toString();
  const returned = page.waitForRequest((request) => request.url().startsWith(BACK), { timeout: 30_000 });
  await page.goto(ask.href).catch(() => undefined); // the last address has no server behind it
  await page
    .locator('button[name="decision"][value="allow"]')
    .click({ timeout: 5_000 })
    .catch(() => undefined);
  const code = new URL((await returned).url()).searchParams.get("code")!;
  const issued = await fetch(server.token_endpoint, {
    method: "POST",
    body: new URLSearchParams({ grant_type: "authorization_code", code, redirect_uri: BACK, client_id: client.client_id, code_verifier: verifier, resource: `${CORE}/mcp` }),
  }).then((r) => r.json());
  expect(issued.error).toBeUndefined();
  token = issued.access_token;
});

test("the gateway lists exactly the tools of the manifest", async () => {
  const manifest = readFileSync("../../deploy/resana/product.yaml", "utf8");
  const block = /^tools:\n((?: {2}\w+: \w+\n)+)/m.exec(manifest)![1]!;
  const { tools } = await rpc("tools/list");
  const names = tools.map((tool: { name: string }) => tool.name).filter((name: string) => name.startsWith("jooya."));
  expect(names.sort()).toEqual([...block.matchAll(/(\w+):/g)].map((m) => `jooya.${m[1]}`).sort());
});

test("a tool outside the allowed scopes is refused and changes nothing", async () => {
  for (const [name, args] of [["change_permission", {}], ["get_my_profile", {}], ["delete_my_data", {}]] as const) {
    const answer = await rpc("tools/call", { name: `jooya.${name}`, arguments: args });
    expect(answer.isError, name).toBe(true);
  }
});

test("ask_jooya searches, and leaves sending to the person", async () => {
  test.setTimeout(90_000);
  expect((await call("ask_jooya", { instruction: "find jobs" })).status).toBe("hunted");
  expect((await call("ask_jooya", { instruction: "send my application" })).status).toBe("requires_human");
});

test("list_jooya_opportunities and list_jooya_applications read the person's rows", async () => {
  expect((await call("list_jooya_opportunities")).opportunities.length).toBeGreaterThan(0);
  expect(Array.isArray((await call("list_jooya_applications")).applications)).toBe(true);
});

test("pause_jooya stops Jooya, and the page says so", async () => {
  expect((await call("pause_jooya", { scope: "all", reason: "test" })).paused).toBe(true);
  await page.goto("/today");
  await expect(page.getByText("جویا متوقف است").first()).toBeVisible();
});

test("the member's Jooya data is deleted again", async () => {
  await page.goto("/account");
  await page.getByRole("button", { name: "پاک کردن اطلاعات من" }).click();
  await page.getByRole("alertdialog").getByRole("button").last().click();
  await expect(page.getByText("اطلاعات شما پاک شد")).toBeVisible();
});
