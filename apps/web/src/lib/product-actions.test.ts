// @vitest-environment node
import { createTranslator } from "next-intl";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { call } from "./api/raw";
import { ORG_COOKIE, SESSION_COOKIE } from "./constants";
import * as actions from "./mutations";

const state = vi.hoisted(() => ({ refresh: vi.fn(), redirect: vi.fn(), locale: "en" }));
vi.mock("next/cache", () => ({ refresh: state.refresh }));
vi.mock("next/navigation", () => ({
  redirect: (target: string) => {
    state.redirect(target);
    throw new Error("navigation");
  },
}));
vi.mock("@/i18n/navigation", () => ({
  getPathname: ({ href, locale }: { href: string; locale: string }) => locale === "en" ? "/en" + href : href,
}));
vi.mock("next-intl/server", () => ({
  getLocale: async () => state.locale,
  getTranslations: async (namespace: string) => createTranslator({ locale: "en", messages: en, namespace: namespace as never }),
}));
vi.mock("next/headers", () => ({
  cookies: async () => new Map([[SESSION_COOKIE, { value: "test-member" }], [ORG_COOKIE, { value: "org_studio" }]]),
}));

type Input = Record<string, string | string[]>;
function form(values: Input) {
  const result = new FormData();
  for (const [key, raw] of Object.entries(values)) {
    for (const item of Array.isArray(raw) ? raw : [raw]) result.append(key, item);
  }
  return result;
}

const requests: { method?: string; url: string; data: unknown; headers: Headers }[] = [];
const transport = vi.fn(async (target: URL, init: RequestInit) => {
  requests.push({
    method: init.method, url: target.pathname + target.search,
    data: typeof init.body === "string" ? JSON.parse(init.body) : undefined, headers: new Headers(init.headers),
  });
  return Response.json(reply);
});
let reply: unknown;
const recorded = () => requests.map(({ method, url, data }) => [method, url, data]);

beforeEach(() => {
  vi.clearAllMocks();
  requests.length = 0;
  reply = {};
  state.locale = "en";
  vi.stubEnv("ENVIRONMENT", "development");
  vi.stubEnv("SESSION_SECRET", "local synthetic session ".repeat(3));
  vi.stubEnv("API_INTERNAL_URL", "http://127.0.0.1:9340");
  vi.stubGlobal("fetch", transport);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it("keeps public, personal, selected and remembered workspace requests distinct", async () => {
  await call("GET", "/example", { anonymous: true, query: { q: "A & B", page: 1, archived: false, extra: null, skip: "" } });
  await call("GET", "/example", { personal: true });
  await call("GET", "/example", { org: "org_second" });
  await call("GET", "/example");
  expect(requests[0]!.url).toBe("/example?q=A+%26+B&page=1&archived=false");
  expect(requests.map(({ headers }) => headers.get("x-resana-org"))).toEqual([null, null, "org_second", "org_studio"]);
  expect(requests.map(({ headers }) => headers.has("authorization"))).toEqual([false, true, true, true]);
});

it("retains an unavailable action for review without refreshing or resubmitting", async () => {
  transport.mockRejectedValueOnce(new Error("interrupted transport"))
    .mockResolvedValueOnce(new Response("unreadable", { status: 503 }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  await expect(actions.resume()).resolves.toMatchObject({ ok: false, error: { status: 504, code: "no-answer" } });
  await expect(actions.removeResume()).resolves.toMatchObject({ ok: false, error: { status: 503 } });
  expect(state.refresh).not.toHaveBeenCalled();
  await expect(actions.removeResume()).resolves.toMatchObject({ ok: true });
  expect(transport).toHaveBeenCalledTimes(3);
  expect(state.refresh).toHaveBeenCalledOnce();
});

it("redirects only after onboarding with deduplicated roles and a salary in rials", async () => {
  const input = form({
    target_roles: "Editor، Writer, Editor", cities: "Shiraz", min_salary: "۳۵٬۰۰۰٬۰۰۰", skills: "Copy\nProofreading",
    blocked: "North Books; South Press", daily_cap: "۲", autonomy_level: "review",
  });
  await expect(actions.start(input)).rejects.toThrow("navigation");
  expect(requests[0]).toMatchObject({
    method: "POST", url: "/v1/seekers/onboard",
    data: {
      target_roles: ["Editor", "Writer"], cities: ["Shiraz"], min_salary: 350000000, salary_currency: "IRR",
      primary_channel: "web", daily_cap: 2, skills: ["Copy", "Proofreading"],
      blocked_employers: [{ employer_name: "North Books" }, { employer_name: "South Press" }],
    },
  });
  expect(state.redirect).toHaveBeenCalledWith("/en/today");
});

it("separates pay and working preferences from explicit application permissions", async () => {
  await actions.saveCriteria(form({ cities: "Yazd", contract_types: ["contract", "full_time"], max_age_days: "٧" }));
  await actions.savePermission(form({ autonomy_level: "review", daily_cap: "۳", followup_days: "١٤" }));
  await actions.saveLetterStyle(form({ language: "fa", tone: "formal", length: "brief" }));
  expect(recorded()).toEqual([
    ["PUT", "/v1/seekers/me/criteria", {
      cities: ["Yazd"], target_roles: [], remote_preference: "any", min_salary: null, salary_currency: "IRR",
      contract_types: ["contract", "full_time"], levels: [], max_age_days: 7,
    }],
    ["PUT", "/v1/seekers/me/autonomy", { autonomy_level: "review", daily_cap: 3, followup_days: 14 }],
    ["PUT", "/v1/seekers/me/letters", { language: "fa", length: "brief", tone: "formal", closing: "" }],
  ]);
});

it("scopes each verified fact and blocked employer edit to the intended object", async () => {
  await actions.addFact(form({ category: "skill", content: "  Proofreading  " }));
  await actions.blockEmployer(form({ employer_name: "North Books", domains: "books.example, nc.example", is_current_employer: "on" }));
  await actions.removeFact(form({ id: "fact-a" }));
  await actions.unblockEmployer(form({ id: "block-b" }));
  expect(recorded()).toEqual([
    ["POST", "/v1/seekers/me/facts", { category: "skill", content: "Proofreading" }],
    ["POST", "/v1/seekers/me/blocked-employers", { employer_name: "North Books", domains: ["books.example", "nc.example"], is_current_employer: true }],
    ["DELETE", "/v1/seekers/me/facts/fact-a", undefined],
    ["DELETE", "/v1/seekers/me/blocked-employers/block-b", undefined],
  ]);
});

it("runs a selected search once, then treats stop and reversal as distinct actions", async () => {
  reply = { postings_evaluated: 4, opportunities_found: 2 };
  expect(await actions.hunt(form({ search: "search_a" }))).toMatchObject({ ok: true, message: "4 openings checked, 2 new" });
  await actions.hunt(form({}));
  await actions.stopRun(form({ id: "run_a" }));
  await actions.undoRun(form({ id: "run_a" }));
  expect(requests.map(({ url }) => url)).toEqual([
    "/v1/opportunities/hunt?search_id=search_a", "/v1/opportunities/hunt",
    "/v1/opportunities/hunts/run_a/stop", "/v1/opportunities/hunts/run_a/undo",
  ]);
});

it("treats a pasted description separately from a URL and jumps to the returned opportunity", async () => {
  await actions.scorePosting(form({ posting: "QA editor for a local magazine" }));
  expect(state.redirect).not.toHaveBeenCalled();
  state.locale = "fa";
  reply = { opportunity_id: "opening_a" };
  await expect(actions.scorePosting(form({ posting: "https://example.test/editor" }))).rejects.toThrow("navigation");
  expect(requests.map(({ data }) => data)).toEqual([{ text: "QA editor for a local magazine" }, { url: "https://example.test/editor" }]);
  expect(state.redirect).toHaveBeenCalledWith("/opportunities/opening_a");
  await actions.readOpening(form({ id: "opening_a" }));
  await actions.saveOpportunity(form({ id: "opening_a" }));
  await actions.dismissOpportunity(form({ id: "opening_b" }));
  expect(recorded().slice(2)).toEqual([
    ["POST", "/v1/opportunities/opening_a/read", undefined],
    ["POST", "/v1/opportunities/opening_a/save", undefined],
    ["POST", "/v1/opportunities/opening_b/dismiss", { reason: "not_interested" }],
  ]);
});

it("rejects an empty selection and undoes only the supplied bulk receipt", async () => {
  expect(await actions.decideSeveral(form({ decision: "save" }))).toMatchObject({ ok: false, error: { status: 422 } });
  expect(transport).not.toHaveBeenCalled();
  await actions.decideSeveral(form({ decision: "dismiss:distance", opening: ["a", "b"], expected_status: "discovered" }));
  await actions.decideSeveral(form({ undo_id: "batch-7", opening: ["c"] }));
  expect(recorded()).toEqual([
    ["POST", "/v1/opportunities/several", { ids: ["a", "b"], decision: "dismiss", reason: "distance", expected_status: "discovered" }],
    ["POST", "/v1/opportunities/several/batch-7/undo", undefined],
  ]);
});

it("separates a preview from creating, editing and removing a saved search", async () => {
  await actions.readSearch("An editor in Shiraz");
  await actions.trySearch(form({ min_salary: "۹۰", days: ["1", "3"] }));
  await actions.saveSearch(form({ target_roles: "Editor", name: "Morning", days: "3", hour: "۰", is_active: "on" }));
  await actions.saveSearch(form({ id: "s1", min_match_score: "۸۱", daily_limit: "۴" }));
  await actions.removeSearch(form({ id: "s1" }));
  expect(requests.map(({ method, url }) => [method, url])).toEqual([
    ["POST", "/v1/searches/read"], ["POST", "/v1/searches/trial"], ["POST", "/v1/searches"],
    ["PUT", "/v1/searches/s1"], ["DELETE", "/v1/searches/s1"],
  ]);
  expect(requests[0]!.data).toEqual({ text: "An editor in Shiraz" });
  expect(requests[1]!.data).toMatchObject({ min_salary: 900, min_match_score: 70, days: [1, 3], is_active: false });
  expect(requests[2]!.data).toMatchObject({ name: "Morning", hour: 0, days: [3], is_active: true });
  expect(requests[3]!.data).toMatchObject({ min_match_score: 81, daily_limit: 4, min_salary: null, hour: 8 });
});

it("interprets pay in toman exactly once and sends the mode field only for a mode rule", async () => {
  await actions.readRule("Skip full-time openings");
  await actions.tryRule(form({ id: "pay", kind: "pay_below", value: "۵٬۰۰۰" }));
  await actions.saveRule(form({ kind: "mode", mode: "remote", value: "stale" }));
  await actions.saveRule(form({ id: "rule-1", kind: "employer", value: "North Books", mode: "stale" }));
  await actions.switchRule(form({ id: "rule-1", status: "paused" }));
  await actions.removeRule(form({ id: "rule-1" }));
  expect(recorded()).toEqual([
    ["POST", "/v1/rules/read", { text: "Skip full-time openings" }],
    ["POST", "/v1/rules/trial", { rule: { kind: "pay_below", value: "50000" }, rule_id: "pay" }],
    ["POST", "/v1/rules", { kind: "mode", value: "remote" }],
    ["PUT", "/v1/rules/rule-1", { value: "North Books" }],
    ["PUT", "/v1/rules/rule-1", { status: "paused" }],
    ["DELETE", "/v1/rules/rule-1", undefined],
  ]);
});

it("never treats a partial approval or mismatched receipt as a completed review", async () => {
  reply = { approval_card_id: "card_1" };
  await expect(actions.prepareLetter(form({ id: "post_2" }))).rejects.toThrow("navigation");
  expect(state.redirect).toHaveBeenCalledWith("/en/approvals/card_1");
  state.redirect.mockClear();
  const fields = { id: "card_1", decision: "approved", review: "direct", letter: "An edited letter", answers: "{}",
    hours: "6", resumeVersion: "resume_4", confirm: "ok" };
  expect(await actions.decide(form({ ...fields, confirm: "" }))).toMatchObject({ ok: false, error: { status: 422 } });
  expect(requests).toHaveLength(1);
  reply = { card_id: "other", decision: "approved", submission_id: "send_9" };
  expect(await actions.decide(form(fields))).toMatchObject({ ok: false, error: { status: 502 } });
  expect(state.redirect).not.toHaveBeenCalled();
  expect(requests[1]).toMatchObject({ url: "/v1/approvals/card_1/decision",
    data: { decision: "approved", expected_resume_id: "resume_4", cancel_window_hours: 6, edited_cover_letter: "An edited letter" } });
  reply = { card_id: "card_1", decision: "rejected", submission_id: "rejection_6" };
  await expect(actions.decide(form({ ...fields, decision: "rejected" }))).rejects.toThrow("navigation");
  expect(requests[2]!.data).toEqual({ decision: "rejected" });
  expect(state.redirect).toHaveBeenCalledWith("/en/applications/rejection_6");
});

it("tracks manual dispatch, follow-up and retry as separate person-initiated operations", async () => {
  const item = form({ id: "s2", resume: "yes", resumeVersion: "v7" });
  await actions.markSent(item);
  reply = { id: "followup_card" };
  await expect(actions.proposeFollowup(item)).rejects.toThrow("navigation");
  expect(state.redirect).toHaveBeenCalledWith("/en/approvals/followup_card");
  await actions.markFollowupSent(item);
  await expect(actions.retryApplication(item)).rejects.toThrow("navigation");
  expect(state.redirect).toHaveBeenLastCalledWith("/en/applications/s2");
  expect(recorded()).toEqual([
    ["POST", "/v1/submissions/s2/mark-sent", { with_resume: true }],
    ["POST", "/v1/submissions/s2/followup", undefined],
    ["POST", "/v1/submissions/s2/followup/mark-sent", undefined],
    ["POST", "/v1/submissions/s2/retry", { expected_resume_id: "v7" }],
  ]);
});

it("hands Separ only a language-appropriate link and the handover reference", async () => {
  reply = { url: "https://separ.example.test/offers?old=discard", handover: "offer_17" };
  const f = form({ id: "s2", salary: "not a URL parameter" });
  await expect(actions.compareOffer(f)).rejects.toThrow("navigation");
  expect(state.redirect).toHaveBeenLastCalledWith("https://separ.example.test/en/offers?from=jooya&handover=offer_17");
  state.locale = "fa";
  await expect(actions.compareOffer(f)).rejects.toThrow("navigation");
  expect(state.redirect).toHaveBeenLastCalledWith("https://separ.example.test/offers?from=jooya&handover=offer_17");
});

it("requires a deliberate import before reusing a resume", async () => {
  await expect(actions.acceptImport(form({}))).rejects.toThrow("navigation");
  expect(requests).toHaveLength(0);
  expect(state.redirect).toHaveBeenCalledWith("/en/settings/facts");
  await expect(actions.acceptImport(form({ id: "hof_ABC123abc456" }))).rejects.toThrow("navigation");
  await actions.removeResume();
  expect(recorded()).toEqual([
    ["POST", "/v1/imports/hof_ABC123abc456/accept", undefined],
    ["DELETE", "/v1/resume", undefined],
  ]);
});

it("keeps a dated outward pause distinct from an indefinite pause", async () => {
  vi.useFakeTimers();
  try {
    vi.setSystemTime(new Date("2026-12-25T12:00:00Z"));
    await actions.stop(form({ scope: "outward", days: "۷" }));
    await actions.stop(form({}));
    await actions.resume();
    expect(recorded()).toEqual([
      ["POST", "/v1/emergency/stop", { scope: "outward", until: "2027-01-01T12:00:00.000Z", channel: "web" }],
      ["POST", "/v1/emergency/stop", { scope: "all", until: null, channel: "web" }],
      ["POST", "/v1/emergency/resume", undefined],
    ]);
  } finally {
    vi.useRealTimers();
  }
});

it("retains the newest eight chat turns and confirms the profile only on request", async () => {
  const history = Array.from({ length: 11 }, (_, n) => ({ role: "user" as const, content: "Turn " + n }));
  history.push({ role: "user", content: "z".repeat(2300) });
  state.locale = "fa";
  await actions.say("x".repeat(21000), history, true);
  expect(requests).toHaveLength(1);
  expect(requests[0]!.data).toEqual({
    message: "x".repeat(20000), locale: "fa", reset: true,
    history: [...history.slice(4, 11), { role: "user", content: "z".repeat(2000) }],
  });
  await actions.confirmProfile();
  await actions.hideAdvice(form({ key: "location" }));
  expect(recorded().slice(1)).toEqual([
    ["POST", "/v1/chat/confirm", { locale: "fa" }],
    ["POST", "/v1/advice/hide", { key: "location" }],
  ]);
});
