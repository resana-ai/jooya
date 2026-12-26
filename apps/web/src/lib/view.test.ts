import { expect, it } from "vitest";
import { words } from "./form";
import { applicationStatus, clockParts, huntStep, kitText, needsAttention, offsetOf, reasonCode } from "./view";

const row = { status: "submitted", status_reason: null, external_status: null, channel: "resana_apply" };

it("prefers the employer's answer over 'sent', but never over a cancellation", () => {
  expect(applicationStatus(row)).toBe("submitted");
  expect(applicationStatus({ ...row, external_status: "interview" })).toBe("interview");
  expect(applicationStatus({ ...row, status: "cancelled", external_status: "interview" })).toBe("cancelled");
});

it("asks for attention only while the person can still act", () => {
  expect(["veto_window", "awaiting_user", "queued", "submitted", "cancelled"].filter((status) => needsAttention({ status }))).toEqual(["veto_window", "awaiting_user"]);
});

it("closes cancellation after its deadline without assuming delivery", () => {
  const held = { ...row, status: "veto_window" };
  const veto_until = "2000-01-01T00:00:00Z";
  expect(applicationStatus({ ...held, veto_until })).toBe("elapsed");
  expect(applicationStatus({ ...held, veto_until: "2100-01-01T00:00:00Z" })).toBe("veto_window");
  expect(applicationStatus({ ...row, veto_until })).toBe("submitted");
});

it("reads the code of a reason with details", () => {
  expect(reasonCode("daily_cap_reached:cap=3")).toBe("daily_cap_reached");
  expect(reasonCode(null)).toBeNull();
});

it("ignores a page start that is not one", () => {
  expect(["40", "-1", "1.5", "x", undefined, "99999"].map(offsetOf)).toEqual([40, 0, 0, 0, 0, 0]);
});

it("splits lists on Persian and Latin commas and new lines, once each", () => {
  const form = new FormData();
  form.set("skills", "پایتون، SQL, جنگو\nSQL ");
  expect(words(form, "skills")).toEqual(["پایتون", "SQL", "جنگو"]);
});

it("shows hours while there are any, then minutes and seconds", () => {
  expect(clockParts(2 * 3600_000)).toEqual({ value: "2:00", hours: true });
  expect(clockParts(3 * 60_000 + 7_000)).toEqual({ value: "3:07", hours: false });
  expect(clockParts(-5)).toEqual({ value: "0:00", hours: false });
});

it("every step of a search has a sentence", () => {
  expect(huntStep({ kind: "asked", rule: null })).toBe("asked");
  expect(huntStep({ kind: "skipped", rule: "pay" })).toBe("pay");
  expect(huntStep({ kind: "skipped", rule: "new-rule" })).toBe("other");
  expect(huntStep({ kind: "skipped", rule: "own_no_pay" })).toBe("own_no_pay");
});

it("counts only the answers that are sent, in the form the API sends them", () => {
  const answers = [
    { question: "Notice?", answer: " One month ", send: true },
    { question: "Pay?", answer: "80", send: false },
    { question: "Visa?", answer: " ", send: true },
  ];
  expect(kitText(" Hello ", answers)).toBe("Hello\n\nNotice?\nOne month");
});
