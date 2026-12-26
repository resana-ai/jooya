import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import type { components } from "@/lib/api/schema";
import { MESSAGES, renderUI } from "@/test/intl";
import { RuleEditor } from "./rule-editor";
import { SearchEditor } from "./search-editor";
import { Trial } from "./trial";

const handlers = vi.hoisted(() => ({
  readSearch: vi.fn(), readRule: vi.fn(), trySearch: vi.fn(), tryRule: vi.fn(), saveRule: vi.fn(), saveSearch: vi.fn(),
}));
vi.mock("@/lib/mutations", () => handlers);
const data: components["schemas"]["TrialResponse"] = {
  days: 7, looked: 6, steps: [], kept_count: 3, left_out_count: 3,
  kept: [
    { title: "Copy editor", company_name: "North Studio", city: "Yazd", match_score: 94 },
    { title: "Page designer", company_name: "South Press", salary_floor: 12_000_000 },
  ],
  left_out: [
    { title: "Night shift", company_name: "City Press" },
    { title: "Part time", company_name: "Coast Books", salary_max: 20_000_000 },
  ],
};

beforeEach(() => {
  vi.resetAllMocks();
  handlers.tryRule.mockResolvedValue({ ok: true, data });
  handlers.trySearch.mockResolvedValue({ ok: true, data });
  handlers.saveRule.mockResolvedValue({ ok: true });
});

it.each(["fa", "en"] as const)("discards a %s preview after the rule changes, retaining unsaved input", async (locale) => {
  const t = MESSAGES[locale];
  const user = userEvent.setup();
  renderUI(<RuleEditor rule={{ id: "rule_8", kind: "pay_below", value: "25000000" }} />, locale);
  const field = screen.getByRole("textbox");
  expect(field).toHaveValue("2500000");
  await user.click(screen.getByRole("button", { name: t.trial.run }));
  expect(await screen.findByText(t.trial.nothingSaved)).toBeVisible();
  expect(screen.getByText("Copy editor")).toBeVisible();
  expect(screen.getByText("Night shift")).toBeVisible();
  expect(handlers.tryRule).toHaveBeenCalledOnce();
  expect(Object.fromEntries(handlers.tryRule.mock.calls[0]![0])).toMatchObject({
    id: "rule_8", kind: "pay_below", value: "2500000",
  });
  await user.type(field, "1");
  expect(field).toHaveValue("25000001");
  expect(screen.queryByText("Copy editor")).toBeNull();
  expect(screen.queryByText(t.trial.nothingSaved)).toBeNull();
  expect(handlers.saveRule).not.toHaveBeenCalled();
});

it("never attaches an old answer to a changed search, even if the person changes back", async () => {
  const user = userEvent.setup();
  const gate = Promise.withResolvers<{ ok: true; data: typeof data }>();
  handlers.trySearch.mockReturnValueOnce(gate.promise);
  renderUI(<form><label>Remote<input name="remote" type="checkbox" /></label><Trial action={handlers.trySearch} /></form>, "en");
  await user.click(screen.getByRole("button", { name: MESSAGES.en.trial.run }));
  const remote = screen.getByRole("checkbox");
  await user.click(remote);
  await user.click(remote);
  await act(async () => gate.resolve({ ok: true, data }));
  expect(handlers.trySearch).toHaveBeenCalledOnce();
  expect(screen.queryByText("Copy editor")).toBeNull();
  expect(handlers.saveSearch).not.toHaveBeenCalled();
});

it("an unsuccessful retry leaves no earlier result under the failed form", async () => {
  const user = userEvent.setup();
  renderUI(<form><Trial action={handlers.trySearch} /></form>, "en");
  const run = screen.getByRole("button", { name: MESSAGES.en.trial.run });
  await user.click(run);
  expect(await screen.findByText("Copy editor")).toBeVisible();
  expect(screen.queryByText("Night shift")).toBeNull();
  handlers.trySearch.mockResolvedValueOnce({ ok: false, error: { status: 503, title: "Try later" } });
  await user.click(run);
  await waitFor(() => expect(run).toBeEnabled());
  expect(screen.queryByText("Copy editor")).toBeNull();
  expect(handlers.saveSearch).not.toHaveBeenCalled();
});

it("does not confuse another form's edits with resetting the form that ran the preview", async () => {
  const user = userEvent.setup();
  renderUI(<>
    <form><input aria-label="Other search" /></form>
    <form><Trial action={handlers.trySearch} /><button type="reset">Reset search</button></form>
  </>, "en");
  await user.click(screen.getByRole("button", { name: MESSAGES.en.trial.run }));
  await user.type(screen.getByRole("textbox", { name: "Other search" }), "News");
  expect(await screen.findByText("Copy editor")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Reset search" }));
  expect(screen.queryByText("Copy editor")).toBeNull();
  expect(handlers.trySearch).toHaveBeenCalledOnce();
});

it("requires valid input to try a rule, changes controls with its kind and saves only on request", async () => {
  const t = MESSAGES.en;
  const user = userEvent.setup();
  const { container } = renderUI(<RuleEditor />, "en");
  const kind = container.querySelector('select[name="kind"]')!;
  await user.click(screen.getByRole("button", { name: t.trial.run }));
  expect(handlers.tryRule).not.toHaveBeenCalled();
  await user.selectOptions(kind, "no_pay");
  expect(container.querySelector('[name="value"]')).toBeNull();
  await user.selectOptions(kind, "mode");
  const mode = container.querySelector('select[name="mode"]')!;
  expect(mode).toHaveValue("on_site");
  await user.selectOptions(mode, "remote");
  expect(handlers.saveRule).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: t.common.save }));
  await waitFor(() => expect(handlers.saveRule).toHaveBeenCalledOnce());
  expect(Object.fromEntries(handlers.saveRule.mock.calls[0]![0])).toMatchObject({ kind: "mode", mode: "remote" });
  expect(container.querySelector('select[name="kind"]')).toHaveValue("text_has");
  expect(handlers.readRule).not.toHaveBeenCalled();
});

it("shows a real zero separately from the initial state, and keeps the search editable", async () => {
  handlers.trySearch.mockResolvedValue({ ok: true, data: { ...data, looked: 0, kept_count: 0, left_out_count: 0 } });
  const { container } = renderUI(<SearchEditor />, "en");
  const role = container.querySelector('[name="target_roles"]')!;
  fireEvent.change(role, { target: { value: "Editor" } });
  expect(screen.queryByText(MESSAGES.en.trial.nothing)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: MESSAGES.en.trial.run }));
  expect(await screen.findByText(MESSAGES.en.trial.nothing)).toBeVisible();
  expect(handlers.trySearch).toHaveBeenCalledOnce();
  const fields: FormData = handlers.trySearch.mock.calls[0]![0];
  expect(fields.get("target_roles")).toBe("Editor");
  expect(fields.get("hour")).toBe("8");
  expect(fields.getAll("days").sort()).toEqual(["0", "1", "2", "5", "6"]);
  expect(role).toHaveValue("Editor");
  expect(handlers.saveSearch).not.toHaveBeenCalled();
  expect(handlers.readSearch).not.toHaveBeenCalled();
});
