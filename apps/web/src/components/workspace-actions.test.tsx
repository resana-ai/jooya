import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { chapters } from "./feature-chapters";
import { FeatureMenu } from "./feature-menu";
import { Shell } from "./shell";
import { resume, stop } from "@/lib/mutations";

const push = vi.fn();
vi.mock("@/i18n/navigation", () => ({ Link: "a", usePathname: () => "/today", useRouter: () => ({ push }) }));
vi.mock("@/lib/mutations", () => ({ resume: vi.fn(), stop: vi.fn() }));

beforeEach(() => vi.clearAllMocks());

it.each(["en", "fa"] as const)("opens all %s chapter links from the keyboard, closes with Escape and keeps focus", async (locale) => {
  const user = userEvent.setup();
  renderUI(<FeatureMenu />, locale);
  const trigger = screen.getByRole("button", { name: locale === "fa" ? "امکانات" : "Features" });
  trigger.focus();
  await user.keyboard("{Enter}");
  const menu = within(await screen.findByRole("menu"));
  const prefix = "/reference/index.html?lang=" + locale + "&section=";
  const items = menu.getAllByRole("menuitem");
  const indexed = new Map(items.map((item) => [item.getAttribute("href"), item]));
  for (const chapter of chapters) {
    expect(indexed.get(prefix + "handbook&item=" + encodeURIComponent(chapter.id))).toHaveTextContent(chapter[locale]);
  }
  for (const section of ["handbook", "workflows", "events", "api"]) {
    expect(indexed.get(prefix + section)).toHaveAccessibleName();
  }
  expect(indexed.get("/docs")).toHaveAccessibleName();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(trigger).toHaveFocus());
  expect(screen.queryByRole("menu")).not.toBeInTheDocument();
});

it.each(["en", "fa"] as const)("offers sign out only via POST and routes a %s selection to the right page", async (locale) => {
  const user = userEvent.setup();
  const labels = MESSAGES[locale].shell;
  renderUI(<Shell brand="Workspace" userName="Sam" standing={{ onboarded: false, status: "active", waiting: 0 }}>Overview</Shell>, locale);
  expect(screen.getAllByRole("link", { name: labels.today })[0]).toHaveAttribute("aria-current", "page");
  expect(screen.queryByRole("button", { name: MESSAGES[locale].stop.title })).toBeNull();
  await user.click(screen.getByRole("button", { name: labels.account }));
  const logout = await screen.findByRole("menuitem", { name: labels.signOut });
  expect(logout.closest("form")).toHaveAttribute("method", "post");
  expect(logout.closest("form")).toHaveAttribute("action", "/api/auth/logout");
  await user.keyboard("{Escape}");
  expect(push).not.toHaveBeenCalled();
  await user.keyboard("{Control>}k{/Control}");
  const field = await screen.findByRole("combobox");
  await waitFor(() => expect(field).toHaveFocus());
  await user.type(field, labels.applications);
  await user.keyboard("{Enter}");
  expect(push).toHaveBeenCalledExactlyOnceWith("/applications");
});

it("keeps a count and lets a person inspect or cancel a pause before applying it", async () => {
  const en = MESSAGES.en;
  const user = userEvent.setup();
  vi.mocked(stop).mockResolvedValue({ ok: true });
  renderUI(<Shell brand="Jooya" userName="Pat" standing={{ onboarded: true, status: "active", waiting: 3 }}
    copilot={{ url: "https://core.example.test/copilot", org: "studio" }}>Overview</Shell>, "en");
  expect(screen.getAllByRole("link", { name: new RegExp(en.shell.approvals) })[0]).toHaveTextContent("3");
  const opener = screen.getByRole("button", { name: en.stop.title });
  await user.click(opener);
  const dialog = within(await screen.findByRole("dialog"));
  expect(dialog.getByText(en.stop.body)).toBeVisible();
  await user.click(dialog.getByRole("button", { name: en.common.cancel }));
  expect(stop).not.toHaveBeenCalled();
  await user.click(opener);
  await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: en.stop.confirm }));
  await waitFor(() => expect(stop).toHaveBeenCalledOnce());
  const form = vi.mocked(stop).mock.calls[0]![0];
  expect(form.get("scope")).toBe("all");
  expect(form.get("days")).toBe("");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

it.each(["outward", "all"])("acknowledges a %s pause without automatically resuming work", async (pauseScope) => {
  const t = MESSAGES.en.stop;
  const user = userEvent.setup();
  renderUI(<Shell brand="Jooya" userName="Pat" standing={{ onboarded: true, status: "paused", waiting: 0, pauseScope,
    pausedUntil: pauseScope === "all" ? "2026-12-31T10:00:00Z" : null }}>Overview</Shell>, "en");
  expect(screen.getByText(pauseScope === "outward" ? t.pausedOutward : t.paused)).toBeVisible();
  expect(screen.queryByRole("button", { name: t.title })).toBeNull();
  await user.click(screen.getByRole("button", { name: t.resume }));
  expect(await screen.findByText(t.resumeBody)).toBeVisible();
  await user.keyboard("{Escape}");
  expect(resume).not.toHaveBeenCalled();
});
