import type { components } from "./api/schema";

/** Small decisions about what a record means for the person, kept out of the pages so they can be tested. */

type Schemas = components["schemas"];
type Application = Pick<Schemas["SubmissionResponse"], "status" | "status_reason" | "external_status" | "channel">;

/** The first word of a reason such as "daily_cap_reached:3" is a code the messages know. */
export const reasonCode = (reason: string | null | undefined): string | null => reason?.split(":")[0]?.trim() || null;

/** What the employer's side says wins over "sent". */
export const applicationStatus = ({ status, external_status, veto_until }: Application & { veto_until?: string | null }): string => {
  if (status === "veto_window" && veto_until && Date.parse(veto_until) <= Date.now()) return "elapsed";
  return status === "submitted" && external_status ? external_status : status;
};

/** Something the person still has to do or may still stop. */
export const needsAttention = ({ status }: Pick<Application, "status">): boolean => status === "veto_window" || status === "awaiting_user";

/** Still on its way: the page asks again until it settles. */
export const inTransit = ({ status }: Pick<Application, "status">): boolean => status === "queued";

/** What a rule of the person can be about. */
export const RULE_KINDS = ["no_pay", "pay_below", "title_has", "text_has", "company", "city", "mode"] as const;
export type RuleKind = (typeof RULE_KINDS)[number];

/** The days of a search, from Saturday, as the API counts them (Monday is 0). */
export const WEEK = [5, 6, 0, 1, 2, 3, 4] as const;

/** The letter and the chosen answers as one text, exactly as the API sends them. */
export function kitText(letter: string, answers: readonly { question: string; answer: string; send: boolean }[]): string {
  const parts = answers.filter((a) => a.send && a.answer.trim()).map((a) => `${a.question}\n${a.answer.trim()}`);
  return [letter.trim(), ...parts].join("\n\n");
}

/** The sentence for one step of a search; a step this version does not know is only counted. */
const STEPS = ["asked", "repeated", "kept", "blocked", "pay", "remote", "city", "contract", "level", "age", "score", "limit", "read", "prepared", ...RULE_KINDS.map((kind) => `own_${kind}` as const)] as const;
export function huntStep({ kind, rule }: Pick<Schemas["HuntStep"], "kind" | "rule">): (typeof STEPS)[number] | "other" {
  const name = kind === "skipped" ? rule : kind;
  return STEPS.find((step) => step === name) ?? "other";
}

/** Where a page of a list starts; the address may say anything. */
export function offsetOf(cursor: string | undefined): number {
  const value = Number(cursor);
  return Number.isInteger(value) && value > 0 && value <= 10_000 ? value : 0;
}

/** Hours and minutes, and seconds in the last hour: "3:07" or "12:40". */
export function clockParts(milliseconds: number): { value: string; hours: boolean } {
  const seconds = Math.max(0, Math.ceil(milliseconds / 1000));
  const pad = (n: number) => String(n).padStart(2, "0");
  const hours = Math.floor(seconds / 3600);
  if (hours) return { value: `${hours}:${pad(Math.floor((seconds % 3600) / 60))}`, hours: true };
  return { value: `${Math.floor(seconds / 60)}:${pad(seconds % 60)}`, hours: false };
}
