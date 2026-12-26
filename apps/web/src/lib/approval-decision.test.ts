// @vitest-environment node
import { beforeEach, expect, it, vi } from "vitest";
import { reviewDecision } from "./approval-decision";
import { cancelApplication, decide, decideSeveral } from "./mutations";

const transport = vi.hoisted(() => ({ call: vi.fn() }));
vi.mock("./api/raw", () => transport);
vi.mock("./api/client", () => ({ isProblem: () => false }));
vi.mock("next-intl/server", () => ({
  getTranslations: async () => (key: string) => key,
  getLocale: async () => "fa",
}));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(to); } }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));
vi.mock("@/i18n/navigation", () => ({ getPathname: ({ locale, href }: {locale: string; href: string}) => "/" + locale + href }));
beforeEach(() => transport.call.mockReset());

function formOf(data: Record<string, string>) {
  const form = new FormData();
  for (const [key, value] of Object.entries(data)) form.set(key, value);
  return form;
}

const direct = {
  id: "card", decision: "approved", confirm: "current", letter: "", review: "direct",
  hours: "2", answers: '{"a1":"Yes"}', resumeVersion: "file_one",
};

it("owns the chosen hold, answers and résumé and sends now only for an explicit empty option", () => {
  expect(reviewDecision(formOf(direct))).toEqual({
    decision: "approved", expected_resume_id: "file_one", confirm: "current",
    cancel_window_hours: 2, answers: { a1: "Yes" }, edited_cover_letter: null,
  });
  expect(reviewDecision(formOf({ ...direct, hours: "", resumeVersion: "" }))).toMatchObject({
    cancel_window_hours: null, expected_resume_id: null,
  });
  const assisted = formOf({ ...direct, review: "assisted", hours: "", letter: "New text" });
  assisted.delete("resumeVersion");
  expect(reviewDecision(assisted)).toEqual({
    decision: "approved", confirm: "current", edited_cover_letter: "New text",
    cancel_window_hours: null, answers: { a1: "Yes" },
  });
  assisted.set("review", "followup");
  assisted.set("answers", "");
  expect(reviewDecision(assisted)).toMatchObject({ answers: null, edited_cover_letter: "New text" });
});

it.each(Object.keys(direct))("missing or duplicated %s cannot trigger a decision", async (key) => {
  const form = formOf(direct);
  form.delete(key);
  await expect(decide(form)).resolves.toMatchObject({ ok: false, error: { status: 422 } });
  form.append(key, "rejected");
  form.append(key, "approved");
  await expect(decide(form)).resolves.toMatchObject({ ok: false, error: { status: 422 } });
  expect(transport.call).not.toHaveBeenCalled();
});

it.each([
  ["decision", "other"], ["review", ""], ["hours", "1"], ["hours", "2.5"], ["hours", "later"],
  ["hours", "  "], ["hours", "0"], ["answers", "["], ["answers", '["unexpected"]'],
  ["answers", '{"a1":"Yes","a2":12}'], ["confirm", ""], ["resumeVersion", "../other"],
])("invalid review fields cannot send or reject (%s)", async (key, value) => {
  await expect(decide(formOf({ ...direct, [key]: value }))).resolves.toMatchObject({ ok: false, error: { status: 422 } });
  expect(transport.call).not.toHaveBeenCalled();
});

it.each(["approved", "rejected"])("opens the matching localized %s receipt only", async (decision) => {
  const form = formOf(decision === "approved" ? direct : { id: "card", decision });
  const data = { decision, card_id: "card", submission_id: "mine" };
  transport.call.mockResolvedValueOnce({ data: { ...data, card_id: "other" }, response: new Response() });
  await expect(decide(form)).resolves.toMatchObject({ ok: false, error: { status: 502 } });
  transport.call.mockResolvedValueOnce({ data, response: new Response() });
  await expect(decide(form)).rejects.toThrow("/fa/applications/mine");
});

it.each([409, 504])("does not mistake another tab's receipt for the decision on HTTP %i", async (status) => {
  transport.call.mockResolvedValueOnce({ response: new Response(null, { status }) });
  await expect(decide(formOf(direct))).resolves.toMatchObject({ ok: false, error: { status } });
  expect(transport.call).toHaveBeenCalledTimes(1);
});

it("does not announce a cancellation for an unrelated application, late receipt or an empty body", async () => {
  const form = formOf({ id: "mine" });
  const receipt = { id: "mine", status: "cancelled", status_reason: "cancelled_by_user" };
  for (const data of [{}, { ...receipt, id: "other" }, { ...receipt, status: "submitted" }]) {
    transport.call.mockResolvedValueOnce({ data, response: new Response() });
    await expect(cancelApplication(form)).resolves.toMatchObject({ ok: false, error: { status: 502 } });
  }
  transport.call.mockResolvedValueOnce({ data: receipt, response: new Response() });
  await expect(cancelApplication(form)).resolves.toMatchObject({ ok: true, data: receipt });
});

it("restores using only the receipt and never supplies an inferred reason or IDs", async () => {
  transport.call.mockResolvedValueOnce({ data: { changed: [], left: 1 }, response: new Response() });
  const form = formOf({ undo_id: "mine-01", opening: "other", decision: "dismiss:not_interested" });
  await expect(decideSeveral(form)).resolves.toMatchObject({ ok: true, data: { left: 1 } });
  expect(transport.call).toHaveBeenCalledWith("POST", "/v1/opportunities/several/mine-01/undo", { body: undefined, timeout: undefined });
  await expect(decideSeveral(formOf({ undo_id: "../other" }))).rejects.toThrow("Invalid undo_id");
  expect(transport.call).toHaveBeenCalledTimes(1);
});

it("guards a bulk decision by the view where the user made it", async () => {
  transport.call.mockResolvedValueOnce({ data: { changed: [], left: 1 }, response: new Response() });
  await decideSeveral(formOf({ opening: "old", expected_status: "saved", decision: "dismiss:low_salary" }));
  expect(transport.call).toHaveBeenCalledWith("POST", "/v1/opportunities/several", {
    body: { ids: ["old"], decision: "dismiss", reason: "low_salary", expected_status: "saved" },
    timeout: undefined,
  });
});
