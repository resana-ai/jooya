import { beforeEach, expect, it, vi } from "vitest";
import { chooseWorkspace } from "./workspace";

const { set, getMe } = vi.hoisted(() => ({ set: vi.fn(), getMe: vi.fn() }));
vi.mock("next/headers", () => ({ cookies: async () => ({ set }) }));
vi.mock("next-intl/server", () => ({ getTranslations: async () => () => "Choose another workspace." }));
vi.mock("./env", () => ({ env: () => ({ APP_URL: "https://jooya.test" }) }));
vi.mock("./session", () => ({ getMe }));

beforeEach(() => {
  set.mockClear();
  getMe.mockReset().mockResolvedValue({ org_id: "org_north", orgs: [{ id: "org_north" }, { id: "org_south" }] });
});

function select(org: string) {
  const form = new FormData();
  form.set("org_id", org);
  return chooseWorkspace(form);
}

it("persists a selected membership in a server-only cookie", async () => {
  expect(await select("org_south")).toMatchObject({ ok: true });
  expect(set).toHaveBeenCalledOnce();
  expect(set).toHaveBeenCalledWith("jooya_org", "org_south", expect.objectContaining({
    httpOnly: true,
    sameSite: "lax",
    secure: true,
    path: "/",
  }));
});

it.each(["org_other", "", "org_south/extra"])("requires an exact current membership (%s)", async (id) => {
  expect(await select(id)).toMatchObject({ ok: false, error: { status: 403 } });
  expect(set).not.toHaveBeenCalled();
});

it("rechecks membership after the settings page was opened", async () => {
  getMe.mockResolvedValueOnce({ orgs: [] });
  expect(await select("org_south")).toMatchObject({ ok: false });
  expect(set).not.toHaveBeenCalled();
});
