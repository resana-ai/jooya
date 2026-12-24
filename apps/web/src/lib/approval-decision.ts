import type { components } from "./api/schema";

export const CANCEL_HOURS = [2, 6, 24, 48] as const;

function single(form: FormData, name: string) {
  const entries = form.getAll(name);
  return entries.length === 1 && typeof entries[0] === "string" ? entries[0] : undefined;
}

function answers(raw: string): Record<string, string> | null {
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
    const entries = Object.entries(parsed);
    if (entries.length > 10 || !entries.every(([key, value]) =>
      key.trim() && typeof value === "string" && value.trim() && value.length <= 1000,
    )) return null;
    return Object.fromEntries(entries);
  } catch {
    return null;
  }
}

/** Reject partial or ambiguous forms before any action. Only an explicit, empty window means send now. */
export function reviewDecision(form: FormData): components["schemas"]["ApprovalDecisionRequest"] | null {
  const decision = single(form, "decision");
  if (!single(form, "id")?.match(/^[A-Za-z0-9_-]{1,80}$/)) return null;
  if (decision === "rejected") return { decision };
  if (decision !== "approved") return null;
  const confirm = single(form, "confirm");
  const hours = single(form, "hours");
  const letter = single(form, "letter");
  const selected = single(form, "answers");
  const kind = single(form, "review");
  if (!confirm?.trim() || confirm.length > 64 || letter === undefined || selected === undefined) return null;
  if (kind !== "direct" && kind !== "assisted" && kind !== "followup") return null;
  const window = hours === "" ? null : CANCEL_HOURS.find((n) => String(n) === hours);
  if (window === undefined || (kind !== "direct" && window !== null)) return null;
  const version = single(form, "resumeVersion");
  if (kind === "direct") {
    if (version === undefined || (version !== "" && !/^[A-Za-z0-9_-]{1,80}$/.test(version))) return null;
  } else if (form.has("resumeVersion")) return null;
  const chosen = kind === "followup" ? null : answers(selected);
  if (kind === "followup" ? selected !== "" : !chosen) return null;
  if (letter && !letter.trim()) return null;
  return {
    decision,
    confirm,
    edited_cover_letter: letter.trim() || null,
    ...(kind === "direct" ? { expected_resume_id: version || null } : {}),
    answers: chosen,
    cancel_window_hours: window,
  };
}
