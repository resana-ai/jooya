import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { beforeEach, expect, it, vi } from "vitest";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";
import { MESSAGES, renderUI, translator } from "@/test/intl";
import { Activity } from "./activity";
import { Adviser } from "./adviser";
import { EvidenceList } from "./evidence";
import { HuntButton } from "./hunt-button";
import { HuntRun } from "./hunt-steps";
import { ResumeFile } from "./resume-file";
import { RuleText } from "./rule-text";
import { Score } from "./score";

const fixture = vi.hoisted(() => ({
  get: vi.fn(), hideAdvice: vi.fn(), prepareLetter: vi.fn(), proposeFollowup: vi.fn(),
  removeResume: vi.fn(), decideSeveral: vi.fn(), hunt: vi.fn(), toast: vi.fn(),
  locale: "en" as "en" | "fa",
}));
vi.mock("@/lib/api/client", () => ({ api: async () => ({ GET: fixture.get }) }));
vi.mock("@/lib/mutations", () => fixture);
vi.mock("@resana/ui/toast", () => ({ toast: fixture.toast }));
vi.mock("@/i18n/navigation", () => ({ Link: (props: ComponentProps<"a">) => <a {...props} /> }));
vi.mock("next-intl/server", () => ({
  getTranslations: async (ns: string) => translator(ns, fixture.locale), getLocale: async () => fixture.locale,
}));

const date = "2026-06-21T14:00:00Z";
const read = (data: unknown) => fixture.get.mockResolvedValueOnce({ response: new Response(null, { status: 200 }), data });
const suggestions = (rows: components["schemas"]["AdviceResponse"][]) => read(rows);
beforeEach(() => {
  vi.resetAllMocks();
  fixture.locale = "en";
  for (const action of [fixture.hideAdvice, fixture.proposeFollowup, fixture.prepareLetter, fixture.hunt, fixture.removeResume]) {
    action.mockResolvedValue({ ok: true });
  }
});

it.each(["en", "fa"] as const)("offers exact %s destinations with no action on page load", async (locale) => {
  fixture.locale = locale;
  const t = MESSAGES[locale].adviser;
  suggestions([
    { key: "letter_5", kind: "letter", target_id: "approval_5", at: date, title: "Editor" },
    { key: "rules_2", kind: "rules", count: 2 },
    { key: "skills_3", kind: "facts", count: 3 },
    { key: "pay_7", kind: "empty_search", detail: "pay", count: 7, at: date },
  ]);
  renderUI((await Adviser({}))!, locale);
  expect(screen.getByRole("link", { name: t.letter.label })).toHaveAttribute("href", "/approvals/approval_5");
  expect(screen.getByRole("link", { name: t.rules.label })).toHaveAttribute("href", "/settings/rules");
  expect(screen.getByRole("link", { name: t.facts.label })).toHaveAttribute("href", "/settings/facts");
  expect(screen.getByRole("link", { name: t.empty_search.label })).toHaveAttribute("href", "/settings/searches");
  const advice = screen.getByText(t.empty_search.do).closest("li")!;
  expect(advice).toHaveTextContent(t.rule.pay.replace("{n, number}", formatter(locale).number(7)));
  expect(fixture.hideAdvice).not.toHaveBeenCalled();
  expect(fixture.prepareLetter).not.toHaveBeenCalled();
  await userEvent.click(within(advice).getByRole("button", { name: t.hide }));
  await waitFor(() => expect(fixture.hideAdvice).toHaveBeenCalledOnce());
  expect(fixture.hideAdvice.mock.calls[0]![0].get("key")).toBe("pay_7");
  expect(fixture.proposeFollowup).not.toHaveBeenCalled();
});

it("suppresses duplicate drafting controls on review but keeps the missing skill and pay advice", async () => {
  const t = MESSAGES.en.adviser;
  suggestions([]);
  expect(await Adviser({})).toBeNull();
  suggestions([
    { key: "prepare_4", kind: "prepare", target_id: "opening_4" },
    { key: "letter_6", kind: "letter", target_id: "approval_6" },
    { key: "skill_8", kind: "missing", detail: "Copy editing" },
    { key: "pay_1", kind: "ask_pay" },
  ]);
  renderUI((await Adviser({ opening: "opening_4" }))!, "en");
  expect(fixture.get).toHaveBeenLastCalledWith("/v1/advice", { params: { query: { opportunity_id: "opening_4" } } });
  expect(screen.getByText(t.onReview)).toBeVisible();
  expect(screen.getByText(t.ask_pay.why)).toBeVisible();
  expect(screen.getByText("Copy editing")).toBeVisible();
  expect(screen.getByRole("link", { name: t.missing.label })).toHaveAttribute("href", "/settings/facts");
  expect(screen.queryByText(t.letter.do)).toBeNull();
  expect(screen.queryByRole("button", { name: t.prepare.label })).toBeNull();
  expect(fixture.prepareLetter).not.toHaveBeenCalled();
});

it("separates application details from letter and follow-up draft actions", async () => {
  const t = MESSAGES.en.adviser;
  suggestions([
    { key: "prepare", kind: "prepare", detail: "Local news", target_id: "opening_4" },
    { key: "follow", kind: "followup", target_id: "app_2", count: 8, title: "Reporter" },
    { key: "interview", kind: "interview", target_id: "app_1", at: date, title: "Writer" },
  ]);
  renderUI((await Adviser({}))!, "en");
  expect(screen.getByRole("link", { name: t.interview.label })).toHaveAttribute("href", "/applications/app_1");
  expect(fixture.prepareLetter).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: t.followup.label }));
  await waitFor(() => expect(fixture.proposeFollowup).toHaveBeenCalledOnce());
  expect(fixture.proposeFollowup.mock.calls[0]![0].get("id")).toBe("app_2");
  expect(fixture.prepareLetter).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: t.prepare.label }));
  await waitFor(() => expect(fixture.prepareLetter).toHaveBeenCalledOnce());
  expect(fixture.prepareLetter.mock.calls[0]![0].get("id")).toBe("opening_4");
});

it("checks the résumé source and requires a separate decision for removing Jooya's copy", async () => {
  read(null);
  expect(await ResumeFile()).toBeNull();
  read({ name: "Writer.pdf", created_at: date, from_product: "vitrin" });
  const t = MESSAGES.en.resume;
  renderUI((await ResumeFile())!, "en");
  expect(screen.getByText("Writer.pdf")).toBeVisible();
  expect(screen.getByText(/From Vitrin/)).toBeVisible();
  expect(screen.getByRole("link", { name: t.download })).toHaveAttribute("href", "/api/resume");
  await userEvent.click(screen.getByRole("button", { name: t.remove }));
  const prompt = await screen.findByRole("alertdialog");
  expect(prompt).toHaveTextContent(t.removeBody);
  expect(fixture.removeResume).not.toHaveBeenCalled();
  await userEvent.click(within(prompt).getByRole("button", { name: t.remove }));
  await waitFor(() => expect(fixture.removeResume).toHaveBeenCalledOnce());
});

it.each(["en", "fa"] as const)("shows %s rule evidence separately from model-chosen quotes", (locale) => {
  const t = MESSAGES[locale].evidence;
  renderUI(<>
    <Score value={82} />
    <EvidenceList items={[
      { side: "for", about: "skill", name: "Editing", quote: "Edit reports for print", by: "rule" },
      { side: "against", about: "no_pay", quote: "توافقی", by: "model" },
    ]} />
    <EvidenceList items={undefined} />
  </>, locale);
  expect(screen.getByText(formatter(locale).percent(0.82))).toBeVisible();
  expect(screen.getByRole("heading", { name: t.for })).toBeVisible();
  expect(screen.getByRole("heading", { name: t.against })).toBeVisible();
  const selected = screen.getByText(t.byModel).closest("li");
  expect(selected).toHaveTextContent(t.about.no_pay);
  expect(selected).toHaveTextContent("توافقی");
  expect(selected).not.toHaveTextContent("Edit reports for print");
  expect(screen.getByText("توافقی")).toHaveAttribute("dir", "auto");
  expect(screen.getByText(t.none)).toBeVisible();
});

it("explains the source, salary units, working mode and destination of a scheduled search", async () => {
  const t = MESSAGES.en;
  const run: components["schemas"]["HuntRunResponse"] = {
    id: "run_7", created_at: date, search_name: "Press", run_type: "scheduled_daily", status: "completed",
    postings_evaluated: 12, opportunities_found: 3, blocked_filtered: 2, duration_ms: 20, model_calls: 0, model_tokens: 0,
    steps: [
      { kind: "asked", count: 12, query: "News editor" },
      { kind: "skipped", count: 2, rule: "own_pay_below", query: "20000000" },
      { kind: "skipped", count: 2, rule: "own_mode", query: "remote" },
      { kind: "skipped", count: 3, rule: "age", limit: 5 },
      { kind: "kept", count: 3 },
    ],
  };
  renderUI(<><HuntRun run={run} link /><RuleText kind="text_has" value="Staff only" /><HuntButton search="press" /></>, "en");
  expect(screen.getByText(/12 checked, 3 fit, 2/)).toBeVisible();
  expect(screen.getByRole("link")).toHaveAttribute("href", "/opportunities/searches/run_7");
  expect(screen.getByText("Staff only")).toBeVisible();
  await userEvent.click(screen.getByText(t.today.steps));
  const details = screen.getByRole("list");
  expect(details).toHaveTextContent("News editor");
  expect(details).toHaveTextContent(formatter("en").money(20_000_000));
  expect(details).toHaveTextContent(t.opportunities.modes.remote);
  expect(details).toHaveTextContent("older than 5 days");
  expect(fixture.hunt).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: t.opportunities.hunt }));
  await waitFor(() => expect(fixture.hunt).toHaveBeenCalledOnce());
  expect(fixture.hunt.mock.calls[0]![0].get("search")).toBe("press");
});

it("restores only the chosen receipt from activity, including a partial result and a failed retry", async () => {
  fixture.decideSeveral.mockResolvedValueOnce({ ok: true, data: { changed: ["opening_1"], left: 1 } })
    .mockResolvedValueOnce({ ok: false, error: { title: "Receipt expired" } });
  const t = MESSAGES.en;
  renderUI(<Activity items={[
    { id: "receipt_2", actor: "user", action_type: "openings_selected", created_at: date, details: { count: 2 }, can_undo: true },
    { id: "result_3", actor: "employer", action_type: "application_offer", created_at: date, details: { company_name: "Press" }, can_undo: false },
    { id: "result_5", actor: "assistant", action_type: "other_event", created_at: date, details: { source: "jaryan" }, can_undo: false },
  ]} />, "en");
  expect(screen.getByText(t.activity.types.application_offer)).toBeVisible();
  expect(screen.getByText("From Jaryan")).toBeVisible();
  expect(screen.getByText(t.activity.other)).toBeVisible();
  const restore = screen.getByRole("button", { name: t.opportunities.restoreSelection });
  expect(fixture.decideSeveral).not.toHaveBeenCalled();
  await userEvent.click(restore);
  expect(Object.fromEntries(fixture.decideSeveral.mock.calls[0]![0])).toEqual({ undo_id: "receipt_2" });
  await waitFor(() => expect(fixture.toast).toHaveBeenCalledWith(expect.objectContaining({
    tone: "success", description: expect.stringMatching(/1/),
  })));
  await userEvent.click(restore);
  await waitFor(() => expect(fixture.toast).toHaveBeenLastCalledWith({ tone: "danger", title: "Receipt expired" }));
});
