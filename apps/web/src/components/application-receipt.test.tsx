import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import type { components } from "@/lib/api/schema";
import { MESSAGES, renderUI } from "@/test/intl";
import { ApplicationReceipt, ReceiptTimeline } from "./application-receipt";

const sent: components["schemas"]["SubmissionResponse"] = {
  id: "receipt-7", package_id: "letter-2", opportunity_id: "opening-3",
  job_title: "Editor", company_name: "North Books", channel: "resana_apply",
  status: "submitted", external_id: "N-45",
  created_at: "2026-11-01T09:20:00Z", approved_at: "2026-11-02T14:00:00Z",
  submitted_at: "2026-11-03T10:55:00Z",
};
const viewed = { kind: "application_viewed", at: "2026-11-04T11:30:00Z" };

it.each(["en", "fa"] as const)("distinguishes Resana delivery from manual tracking in %s", (locale) => {
  const text = MESSAGES[locale].applications;
  const { unmount } = renderUI(<ApplicationReceipt submission={sent} manage="/en/account" />, locale);
  const region = within(screen.getByRole("region", { name: text.receipt }));
  expect(region.getByRole("heading")).toHaveTextContent(text.sent);
  expect(region.getByText(/North Books/)).toBeVisible();
  expect(region.getByRole("link", { name: text.manageInResana })).toHaveAttribute("href", "/en/account");
  expect(region.getByText("N-45")).toHaveAttribute("dir", "ltr");
  expect(region.getByRole("button", { name: text.copyReceipt })).toBeVisible();
  unmount();
  renderUI(<ApplicationReceipt submission={{ ...sent, channel: "manual", external_id: null }} />, locale);
  expect(screen.getByRole("heading")).toHaveTextContent(text.sentByYou);
  expect(screen.getByText(text.manualHelp)).toBeVisible();
  expect(screen.getByText(sent.id)).toBeVisible();
  expect(screen.queryByRole("link")).toBeNull();
});

it.each([
  ["withdrawn", null, "withdrawn", "withdrawnBody"],
  ["consent_revoked", null, "sharingStopped", "sharingStoppedBody"],
  ["interview", "consent_revoked", "sharingStopped", "sharingStoppedBody"],
] as const)("prioritizes the recorded %s or %s over a previous view", (external_status, status_reason, title, help) => {
  const t = MESSAGES.fa.applications;
  renderUI(<ApplicationReceipt submission={{ ...sent, external_status, status_reason }} employer_updates={[viewed]} />);
  expect(screen.getByRole("heading")).toHaveTextContent(t[title]);
  expect(screen.getByText(t[help])).toBeVisible();
  expect(screen.queryByText(MESSAGES.fa.activity.types.application_viewed)).toBeNull();
  expect(screen.getByText("N-45")).toBeVisible();
});

it.each([
  ["interview", "application_interview", "interviewHelp"],
  ["rejected", "application_rejected", "rejectedHelp"],
  ["hired", "application_hired", "hiredHelp"],
  ["offer", "application_offer", "offerHelp"],
  ["viewed", "application_viewed", "reviewHelp"],
] as const)("shows %s instead of the original delivery", (external_status, title, help) => {
  const t = MESSAGES.en;
  renderUI(<ApplicationReceipt submission={{ ...sent, external_status }} />, "en");
  expect(screen.getByRole("heading")).toHaveTextContent(t.activity.types[title]);
  expect(screen.getByText(t.applications[help])).toBeVisible();
});

it("does not claim an interview is awaiting confirmation when it has a schedule", () => {
  const next = { kind: "interview", state: "scheduled", at: "2026-11-12T10:00:00Z", source: "employer" } as const;
  renderUI(<ApplicationReceipt submission={{ ...sent, external_status: "interview", next_step: next }}
    employer_updates={[{ kind: "application_interview", at: next.at }, viewed]} />, "en");
  expect(screen.getByRole("heading")).toHaveTextContent(MESSAGES.en.activity.types.application_interview);
  expect(screen.queryByText(MESSAGES.en.applications.interviewHelp)).toBeNull();
});

it("keeps the server chronology, labels unknown changes and omits unrecorded dates", () => {
  const t = MESSAGES.en.applications;
  const extra = { kind: "additional_review", at: "2026-11-09T09:20:00Z" };
  const { unmount } = renderUI(<ReceiptTimeline submission={sent} employer_updates={[extra, viewed]} />, "en");
  const events = within(screen.getByRole("list", { name: t.course })).getAllByRole("listitem");
  expect(events.map((row) => row.querySelector("time")?.dateTime))
    .toEqual([extra.at, viewed.at, sent.submitted_at, sent.approved_at, sent.created_at]);
  expect(events[0]).toHaveTextContent(t.employerUpdate);
  expect(events[1]).toHaveTextContent(MESSAGES.en.activity.types.application_viewed);
  unmount();
  renderUI(<ReceiptTimeline submission={{ ...sent, approved_at: null, submitted_at: null }} />, "en");
  expect(screen.getByRole("listitem")).toHaveTextContent(t.prepared);
});
