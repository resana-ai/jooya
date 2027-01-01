"use server";

import { toLatinDigits } from "@resana/ui/format";
import { redirect } from "next/navigation";
import { getLocale, getTranslations } from "next-intl/server";
import { getPathname } from "@/i18n/navigation";
import type { ActionResult } from "./action-result";
import { flag, int, list, pathId, settle, text } from "./actions";
import { call } from "./api/raw";
import { reviewDecision } from "./approval-decision";
import type { components } from "./api/schema";
import { aiEnabled } from "./copilot";
import { latin, words } from "./form";

type Schemas = components["schemas"];
type Method = "POST" | "PUT" | "DELETE";

/** A search asks Core several times and a free model can take most of a minute. */
const SLOW = 110_000;

const send = async <T,>(method: Method, path: string, body?: unknown, timeout?: number) => settle(await call<T>(method, path, { body, timeout }));

async function go(href: string): Promise<never> {
  redirect(getPathname({ href: href as "/", locale: await getLocale() }));
}

// ---- what the person looks for

/** Monthly pay in rials. Only an intentionally blank search field removes a floor. */
function monthlyPay(form: FormData, field: "min_salary" | "value"): number | null | undefined {
  const raw = text(form, field);
  if (raw === undefined) return field === "min_salary" ? null : undefined;
  // Validate groups before removing them. One tenth of a toman is exactly one rial.
  const match = /^(\d+|\d{1,3}([,٬ \u00a0\u202f])\d{3}(?:\2\d{3})*)(?:[.٫](\d))?$/u.exec(toLatinDigits(raw));
  if (!match) return undefined;
  const rials = Number(latin(match[1]!)) * 10 + Number(match[3] ?? 0);
  if (field === "value") return rials > 0 && rials <= 10 ** 12 ? rials : undefined;
  return rials <= 10 ** 15 ? rials : undefined;
}

async function invalidPay(field: "min_salary" | "value") {
  const t = await getTranslations("errors");
  const detail = t(field === "value" ? "payRule" : "salaryFloor");
  return { ok: false as const, error: { status: 422, title: t("invalid"), detail, fields: { [field]: detail } } };
}

const more = (form: FormData) => ({
  contract_types: list(form, "contract_types"),
  levels: list(form, "levels"),
  max_age_days: int(form, "max_age_days") ?? null,
});

const criteria = (form: FormData) => {
  const salary = monthlyPay(form, "min_salary");
  if (salary === undefined) return undefined;
  return {
    target_roles: words(form, "target_roles"),
    cities: words(form, "cities"),
    remote_preference: text(form, "remote_preference") ?? "any",
    min_salary: salary,
    salary_currency: "IRR",
  };
};

export async function start(form: FormData): Promise<ActionResult> {
  const fields = criteria(form);
  if (!fields) return invalidPay("min_salary");
  const result = await send("POST", "/v1/seekers/onboard", {
    ...fields,
    skills: words(form, "skills"),
    autonomy_level: text(form, "autonomy_level"),
    daily_cap: int(form, "daily_cap"),
    primary_channel: "web",
    blocked_employers: words(form, "blocked").map((name) => ({ employer_name: name })),
  });
  if (result.ok) await go("/today");
  return result;
}

export async function saveCriteria(form: FormData): Promise<ActionResult> {
  const fields = criteria(form);
  if (!fields) return invalidPay("min_salary");
  return send("PUT", "/v1/seekers/me/criteria", { ...fields, ...more(form), min_match_score: int(form, "min_match_score") });
}

export async function savePermission(form: FormData): Promise<ActionResult> {
  return send("PUT", "/v1/seekers/me/autonomy", { autonomy_level: text(form, "autonomy_level"), daily_cap: int(form, "daily_cap"), followup_days: int(form, "followup_days") });
}

export async function saveLetterStyle(form: FormData): Promise<ActionResult> {
  return send("PUT", "/v1/seekers/me/letters", { language: text(form, "language"), tone: text(form, "tone"), length: text(form, "length"), closing: text(form, "closing") ?? "" });
}

export async function addFact(form: FormData): Promise<ActionResult> {
  return send("POST", "/v1/seekers/me/facts", { category: text(form, "category"), content: text(form, "content") ?? "" });
}

export async function removeFact(form: FormData): Promise<ActionResult> {
  return send("DELETE", `/v1/seekers/me/facts/${pathId(form, "id")}`);
}

export async function blockEmployer(form: FormData): Promise<ActionResult> {
  return send("POST", "/v1/seekers/me/blocked-employers", {
    employer_name: text(form, "employer_name") ?? "",
    domains: words(form, "domains"),
    is_current_employer: flag(form, "is_current_employer"),
  });
}

export async function unblockEmployer(form: FormData): Promise<ActionResult> {
  return send("DELETE", `/v1/seekers/me/blocked-employers/${pathId(form, "id")}`);
}

// ---- finding

export async function hunt(form: FormData): Promise<ActionResult<Schemas["HuntSummaryResponse"]>> {
  const one = text(form, "search") ? `?search_id=${pathId(form, "search")}` : "";
  const result = await call<Schemas["HuntSummaryResponse"]>("POST", `/v1/opportunities/hunt${one}`, { timeout: SLOW });
  const t = await getTranslations("opportunities");
  const message = result.data ? t("huntDone", { looked: result.data.postings_evaluated, found: result.data.opportunities_found }) : undefined;
  return settle(result, message);
}

export async function scorePosting(form: FormData): Promise<ActionResult<Schemas["EvaluatedOpportunityResponse"]>> {
  const posting = text(form, "posting") ?? "";
  const address = /^https?:\/\/\S+$/.test(posting);
  const result = await send<Schemas["EvaluatedOpportunityResponse"]>(
    "POST",
    "/v1/opportunities/evaluate-external",
    address ? { url: posting } : { text: posting },
    SLOW,
  );
  if (result.ok && result.data?.opportunity_id) await go(`/opportunities/${result.data.opportunity_id}`);
  return result;
}

export async function saveOpportunity(form: FormData): Promise<ActionResult> {
  return send("POST", `/v1/opportunities/${pathId(form, "id")}/save`);
}

export async function dismissOpportunity(form: FormData): Promise<ActionResult> {
  return send("POST", `/v1/opportunities/${pathId(form, "id")}/dismiss`, { reason: text(form, "reason") ?? "not_interested" });
}

/** One decision for the ticked openings; `decision` is "save", "back" or "dismiss:<reason>". */
export async function decideSeveral(form: FormData): Promise<ActionResult<Schemas["SeveralResponse"]>> {
  if (form.has("undo_id")) {
    const receipt = pathId(form, "undo_id");
    return send("POST", `/v1/opportunities/several/${receipt}/undo`);
  }
  const ids = list(form, "opening");
  if (!ids.length) return { ok: false, error: { status: 422, title: (await getTranslations("opportunities"))("chooseFirst") } };
  const [decision, reason] = (text(form, "decision") ?? "").split(":");
  return send("POST", "/v1/opportunities/several", { ids, decision, expected_status: text(form, "expected_status"), ...(reason ? { reason } : {}) });
}

export async function prepareLetter(form: FormData): Promise<ActionResult> {
  const result = await send<Schemas["PreparedOpportunityResponse"]>("POST", `/v1/opportunities/${pathId(form, "id")}/prepare`);
  if (result.ok && result.data) await go(`/approvals/${result.data.approval_card_id}`);
  return result;
}

// ---- deciding and sending

export async function draftLetter(form: FormData): Promise<ActionResult<Schemas["DraftResponse"]>> {
  if (!aiEnabled()) {
    return { ok: false, error: { status: 503, title: (await getTranslations("approvals"))("rewriteIncomplete") } };
  }
  return send("POST", `/v1/approvals/${pathId(form, "id")}/draft`, { language: text(form, "language") ?? "fa" }, SLOW);
}

export async function addQuestions(id: string, questions: string[]): Promise<ActionResult<Schemas["AnswersResponse"]>> {
  // A deployment with an older API must fail here, never fall back to asking a model.
  return send("POST", `/v1/approvals/${encodeURIComponent(id)}/questions`, { questions });
}

export async function askQuestions(id: string, questions: string[], language: "fa" | "en"): Promise<ActionResult<Schemas["AnswersResponse"]>> {
  if (!aiEnabled()) return addQuestions(id, questions);
  return send("POST", `/v1/approvals/${encodeURIComponent(id)}/answers`, { questions, language }, SLOW);
}

export async function removeQuestion(id: string, answer: string): Promise<ActionResult> {
  return send("DELETE", `/v1/approvals/${encodeURIComponent(id)}/answers/${encodeURIComponent(answer)}`);
}

export async function decide(form: FormData): Promise<ActionResult> {
  const decision = reviewDecision(form);
  if (!decision) {
    const t = await getTranslations("approvals");
    return { ok: false, error: { status: 422, title: t("incompleteReview") } };
  }
  const id = pathId(form, "id");
  const result = await send<Schemas["ApprovalDecisionResponse"]>("POST", `/v1/approvals/${id}/decision`, decision, SLOW);
  if (!result.ok) return result;
  // Preserve a stale or interrupted attempt for review. A receipt in another tab
  // may belong to a different version of the text, résumé or cancellation time.
  const receipt = result.data;
  if (!receipt || receipt.card_id !== id || receipt.decision !== decision.decision ||
      typeof receipt.submission_id !== "string" || !/^[A-Za-z0-9_-]{1,80}$/.test(receipt.submission_id)) {
    const t = await getTranslations("approvals");
    return { ok: false, error: { status: 502, title: t("checkStatus") } };
  }
  return go(`/applications/${receipt.submission_id}`);
}

export async function retryApplication(form: FormData): Promise<ActionResult> {
  const id = pathId(form, "id");
  const result = await send<Schemas["ApprovalDecisionResponse"]>("POST", `/v1/submissions/${id}/retry`, {
    expected_resume_id: text(form, "resumeVersion") ?? null,
  }, SLOW);
  if (result.ok) await go(`/applications/${id}`);
  return result;
}

export async function cancelApplication(form: FormData): Promise<ActionResult> {
  const id = pathId(form, "id");
  const result = await send<Schemas["SubmissionResponse"]>("POST", `/v1/submissions/${id}/veto-cancel`);
  if (!result.ok) return result;
  if (result.data?.id === id && result.data.status === "cancelled" && result.data.status_reason === "cancelled_by_user") return result;
  const t = await getTranslations("applications");
  return { ok: false, error: { status: 502, title: t("verifyCancellation") } };
}

export async function markSent(form: FormData): Promise<ActionResult> {
  return send("POST", `/v1/submissions/${pathId(form, "id")}/mark-sent`, { with_resume: text(form, "resume") === "yes" });
}

export async function proposeFollowup(form: FormData): Promise<ActionResult> {
  const result = await send<Schemas["ApprovalCardResponse"]>("POST", `/v1/submissions/${pathId(form, "id")}/followup`);
  if (result.ok && result.data) await go(`/approvals/${result.data.id}`);
  return result;
}

export async function markFollowupSent(form: FormData): Promise<ActionResult> {
  return send("POST", `/v1/submissions/${pathId(form, "id")}/followup/mark-sent`);
}

/** Opens Separ with what Jooya knows about the offer; only the id of the hand-over is in the address. */
export async function compareOffer(form: FormData): Promise<ActionResult> {
  const result = await send<Schemas["OfferLink"]>("POST", `/v1/submissions/${pathId(form, "id")}/offer-handover`);
  if (!result.ok || !result.data) return result;
  const url = new URL(result.data.url);
  if ((await getLocale()) === "en") url.pathname = url.pathname.replace(/\/offers$/, "/en/offers");
  url.search = new URLSearchParams({ from: "jooya", handover: result.data.handover }).toString();
  redirect(url.href as never);
}

// ---- searches, rules and what they did

const searchBody = (form: FormData) => {
  const salary = monthlyPay(form, "min_salary");
  if (salary === undefined) return undefined;
  return {
    name: text(form, "name") ?? null,
    target_roles: words(form, "target_roles"),
    cities: words(form, "cities"),
    remote_preference: text(form, "remote_preference") ?? "any",
    min_salary: salary,
    min_match_score: int(form, "min_match_score") ?? 70,
    hour: int(form, "hour") ?? 8,
    days: list(form, "days").map(Number),
    daily_limit: int(form, "daily_limit") ?? null,
    ...more(form),
    is_active: flag(form, "is_active"),
  };
};

export async function saveSearch(form: FormData): Promise<ActionResult> {
  const body = searchBody(form);
  if (!body) return invalidPay("min_salary");
  return text(form, "id") ? send("PUT", `/v1/searches/${pathId(form, "id")}`, body) : send("POST", "/v1/searches", body);
}

export async function removeSearch(form: FormData): Promise<ActionResult> {
  return send("DELETE", `/v1/searches/${pathId(form, "id")}`);
}

export async function readSearch(sentence: string): Promise<ActionResult<Schemas["SearchDraft"]>> {
  return send("POST", "/v1/searches/read", { text: sentence }, SLOW);
}

export async function trySearch(form: FormData): Promise<ActionResult<Schemas["TrialResponse"]>> {
  const body = searchBody(form);
  if (!body) return invalidPay("min_salary");
  return send("POST", "/v1/searches/trial", body, SLOW);
}

/** Pay is written in toman and kept in rials; the way of working has a list of its own. */
const ruleBody = (form: FormData) => {
  const kind = text(form, "kind") ?? "";
  if (kind === "pay_below") {
    const amount = monthlyPay(form, "value");
    return amount == null ? undefined : { kind, value: String(amount) };
  }
  return { kind, value: text(form, kind === "mode" ? "mode" : "value") ?? "" };
};

export async function saveRule(form: FormData): Promise<ActionResult> {
  const body = ruleBody(form);
  if (!body) return invalidPay("value");
  return text(form, "id") ? send("PUT", `/v1/rules/${pathId(form, "id")}`, { value: body.value }) : send("POST", "/v1/rules", body);
}

export async function switchRule(form: FormData): Promise<ActionResult> {
  return send("PUT", `/v1/rules/${pathId(form, "id")}`, { status: text(form, "status") });
}

export async function removeRule(form: FormData): Promise<ActionResult> {
  return send("DELETE", `/v1/rules/${pathId(form, "id")}`);
}

export async function readRule(sentence: string): Promise<ActionResult<Schemas["RuleIn"]>> {
  return send("POST", "/v1/rules/read", { text: sentence }, SLOW);
}

export async function tryRule(form: FormData): Promise<ActionResult<Schemas["TrialResponse"]>> {
  const rule = ruleBody(form);
  if (!rule) return invalidPay("value");
  return send("POST", "/v1/rules/trial", { rule, rule_id: text(form, "id") ?? null }, SLOW);
}

export async function readOpening(form: FormData): Promise<ActionResult> {
  return send("POST", `/v1/opportunities/${pathId(form, "id")}/read`, undefined, SLOW);
}

export async function stopRun(form: FormData): Promise<ActionResult> {
  return send("POST", `/v1/opportunities/hunts/${pathId(form, "id")}/stop`);
}

export async function undoRun(form: FormData): Promise<ActionResult> {
  return send("POST", `/v1/opportunities/hunts/${pathId(form, "id")}/undo`);
}

export async function hideAdvice(form: FormData): Promise<ActionResult> {
  return send("POST", "/v1/advice/hide", { key: text(form, "key") });
}

// ---- stopping

export async function stop(form: FormData): Promise<ActionResult<Schemas["EmergencyStopResponse"]>> {
  const days = int(form, "days");
  return send("POST", "/v1/emergency/stop", {
    scope: text(form, "scope") ?? "all",
    until: days ? new Date(Date.now() + days * 86_400_000).toISOString() : null,
    channel: "web",
  });
}

export async function resume(): Promise<ActionResult> {
  return send("POST", "/v1/emergency/resume");
}

// ---- talking

export type Turn = Schemas["TurnResponse"];

export async function say(message: string, history: { role: "user" | "assistant"; content: string }[], reset = false): Promise<ActionResult<Turn>> {
  return send("POST", "/v1/chat/turns", {
    message: message.slice(0, 20_000),
    locale: await getLocale(),
    reset,
    history: history.slice(-8).map((turn) => ({ role: turn.role, content: turn.content.slice(0, 2000) })),
  }, SLOW);
}

export async function confirmProfile(): Promise<ActionResult<Turn>> {
  return send("POST", "/v1/chat/confirm", { locale: await getLocale() });
}

// ---- the résumé another product sends

const HANDOFF = /^hof_[0-9A-Za-z]{10,40}$/;

export async function acceptImport(form: FormData): Promise<ActionResult> {
  const id = text(form, "id") ?? "";
  if (!HANDOFF.test(id)) await go("/settings/facts");
  const result = await send("POST", `/v1/imports/${id}/accept`);
  if (result.ok) await go("/settings/facts");
  return result;
}

export async function removeResume(): Promise<ActionResult> {
  return send("DELETE", "/v1/resume");
}
