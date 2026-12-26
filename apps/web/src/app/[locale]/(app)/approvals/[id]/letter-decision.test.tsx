import { toast } from "@resana/ui/toast";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { addQuestions, askQuestions, decide, draftLetter } from "@/lib/mutations";
import { LetterDecision } from "./letter-decision";

vi.mock("@resana/ui/refine", () => ({
  RefineText: ({ surface, write }: { surface: string; write: (text: string) => false | void }) => (
    <>
      <button onClick={() => write("AI edit")}>{surface}</button>
      <button onClick={() => write("سلام")}>Undo refine</button>
      <button onClick={() => write("x".repeat(2_001))}>{surface === "answer" ? "Long answer" : "Long suggestion"}</button>
    </>
  ),
}));
vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));
vi.mock("@/lib/mutations", () => ({ addQuestions: vi.fn(), askQuestions: vi.fn(), decide: vi.fn(async () => ({ ok: true })), draftLetter: vi.fn(async () => ({ ok: true, data: { letter: "متن تازه" } })) }));
beforeEach(() => vi.clearAllMocks());

const show = (props: Partial<Parameters<typeof LetterDecision>[0]> = {}) =>
  render(
    <NextIntlClientProvider locale="fa" messages={fa} timeZone="Asia/Tehran">
      <LetterDecision id="card" confirm="c0de" letter="سلام" employer="دیجی‌نو" kind="application" direct resume={null} paused={false} {...props} />
    </NextIntlClientProvider>,
  );
const sent = () => Object.fromEntries(vi.mocked(decide).mock.calls[0]![0] as FormData);

it.each(["en", "fa"] as const)("names the follow-up separately from the submitted application in %s", async (locale) => {
  const user = userEvent.setup();
  const messages = locale === "fa" ? fa : en;
  const t = messages.approvals;
  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
      <LetterDecision id="card" confirm="review" letter="Hello" employer="Orchard Maps" kind="followup" direct={false} paused={false} />
    </NextIntlClientProvider>,
  );
  expect(screen.getByRole("textbox", { name: t.followup })).toHaveValue("Hello");
  for (const label of [t.approve, t.reject]) {
    const button = screen.getByRole("button", { name: label });
    await user.click(button);
    const dialog = await screen.findByRole("alertdialog");
    if (label === t.approve) {
      expect(dialog).toHaveAccessibleName(t.confirmFollowupTitle);
      expect(dialog).toHaveTextContent(t.confirmFollowup);
    } else {
      expect(dialog).toHaveTextContent(t.rejectFollowup.replace("{employer}", "Orchard Maps"));
    }
    await user.keyboard("{Escape}");
    await waitFor(() => expect(button).toHaveFocus());
  }
  expect(decide).not.toHaveBeenCalled();
});

it("sends nothing before the confirmation, which names the employer and the time to cancel", async () => {
  const user = userEvent.setup();
  show();
  await user.selectOptions(screen.getByRole("combobox", { name: /مهلت لغو/ }), "6");
  await user.click(screen.getByRole("button", { name: "تأیید و ارسال" }));
  const dialog = await screen.findByRole("alertdialog");
  expect(dialog).toHaveTextContent("دیجی‌نو");
  expect(dialog).toHaveTextContent("۶ ساعت");
  expect(decide).not.toHaveBeenCalled();
  await user.click(screen.getAllByRole("button", { name: "تأیید و ارسال" }).at(-1)!);
  await waitFor(() => expect(decide).toHaveBeenCalledOnce());
  expect(sent()).toMatchObject({ id: "card", decision: "approved", hours: "6", letter: "", confirm: "c0de" });
});

it("passes on an edited letter and can take a rewrite back", async () => {
  const user = userEvent.setup();
  show();
  const box = screen.getByDisplayValue("سلام");
  await user.type(box, " دوست عزیز");
  await user.click(screen.getByRole("button", { name: /بازنویسی/ }));
  await waitFor(() => expect(box).toHaveValue("متن تازه"));
  expect(draftLetter).toHaveBeenCalledOnce();
  await user.click(screen.getByRole("button", { name: /برگرداندن/ }));
  expect(box).toHaveValue("سلام دوست عزیز");
});

it("does not approve while Jooya is stopped", () => {
  show({ paused: true });
  expect(screen.getByRole("button", { name: "تأیید و ارسال" })).toBeDisabled();
});

it("keeps approval unavailable when the Core résumé lookup has failed", () => {
  show({ resume: undefined });
  expect(screen.getByText(/نسخهٔ رزومه بررسی نشد/)).toBeVisible();
  expect(screen.getByRole("button", { name: "تأیید و ارسال" })).toBeDisabled();
});

it("previews the exact selected answers and résumé and sends only the reviewed version", async () => {
  const user = userEvent.setup();
  show({
    resume: { id: "file_checked", filename: "final-cv.txt", created_at: "2026-12-21T03:10:30.000Z" },
    answers: [
      { id: "one", question: "Can you travel?", answer: "Only on weekends", send: true, by: "person" },
      { id: "two", question: "Draft", answer: "Do not share this answer", send: false, by: "person" },
    ],
  });
  await user.click(screen.getByRole("button", { name: "تأیید و ارسال" }));
  const dialog = await screen.findByRole("alertdialog");
  expect(dialog).toHaveTextContent("final-cv.txt");
  expect(dialog).toHaveTextContent("Only on weekends");
  expect(dialog).not.toHaveTextContent("Do not share this answer");
  await user.click(screen.getAllByRole("button", { name: "تأیید و ارسال" }).at(-1)!);
  await waitFor(() => expect(decide).toHaveBeenCalledOnce());
  expect(sent()).toMatchObject({ resumeVersion: "file_checked", answers: JSON.stringify({ one: "Only on weekends" }) });
});

it("offers a read-only status check instead of another approval after an interrupted response", async () => {
  vi.mocked(decide).mockRejectedValueOnce(new TypeError("disconnected"));
  const user = userEvent.setup();
  show();
  await user.click(screen.getByRole("button", { name: "تأیید و ارسال" }));
  await user.click(screen.getAllByRole("button", { name: "تأیید و ارسال" }).at(-1)!);
  await screen.findByRole("button", { name: "بررسی وضعیت درخواست" });
  expect(screen.queryByRole("button", { name: "تأیید و ارسال" })).toBeNull();
  expect(decide).toHaveBeenCalledOnce();
});

it("says it sends nothing when the employer is not on Resana", async () => {
  const user = userEvent.setup();
  show({ direct: false });
  await user.click(screen.getByRole("button", { name: "تأیید" }));
  expect(await screen.findByRole("alertdialog")).toHaveTextContent("جویا چیزی نمی‌فرستد");
});

it("says that the letter is being written while the model works", async () => {
  const user = userEvent.setup();
  let done: (value: Awaited<ReturnType<typeof draftLetter>>) => void = () => undefined;
  vi.mocked(draftLetter).mockImplementationOnce(() => new Promise((resolve) => (done = resolve)));
  show();
  expect(screen.queryByText(fa.common.working)).toBeNull();
  await user.click(screen.getByRole("button", { name: /بازنویسی/ }));
  expect(await screen.findByText(fa.common.working)).toBeVisible();
  done({ ok: true, data: { letter: "متن تازه" } });
  await waitFor(() => expect(screen.queryByText(fa.common.working)).toBeNull());
});

it.each([
  [409, "آخرین وضعیت نامه را بررسی کنید"],
  [504, "بررسی ثبت درخواست"],
] as const)("offers a read-only check after a rejected letter gets HTTP %i", async (status, title) => {
  vi.mocked(decide).mockResolvedValueOnce({ ok: false, error: { title, status } });
  const user = userEvent.setup();
  show({ facts: ["Python"], answers: [{ id: "one", question: "Travel?", answer: "Weekends", send: true, by: "person" }] });
  expect(screen.getByRole("button", { name: "answer" })).toBeEnabled();
  const box = screen.getByDisplayValue("سلام");
  await user.type(box, " آزمایشی");
  await user.click(screen.getByRole("button", { name: "رد کردن" }));
  const dialog = await screen.findByRole("alertdialog");
  expect(dialog).toHaveTextContent("دیجی‌نو");
  await user.click(screen.getAllByRole("button", { name: "رد کردن" }).at(-1)!);
  const check = await screen.findByRole("button", { name: "بررسی وضعیت درخواست" });
  await waitFor(() => expect(check).toHaveFocus());
  expect(toast).not.toHaveBeenCalled();
  expect(screen.getByText(title)).toBeVisible();
  expect(box).toHaveValue("سلام آزمایشی");
  expect(box).toHaveAttribute("readonly");
  expect(screen.queryByRole("button", { name: "answer" })).toBeNull();
  expect(screen.getByDisplayValue("Weekends")).toHaveAttribute("readonly");
  expect(screen.queryByRole("button", { name: "تأیید و ارسال" })).toBeNull();
  expect(screen.queryByRole("button", { name: "رد کردن" })).toBeNull();
  expect(sent()).toMatchObject({ decision: "rejected", id: "card" });
  expect(decide).toHaveBeenCalledTimes(1);
});


it("offers the applicant a local template after a failed AI draft, then restores the exact prior edit", async () => {
  const user = userEvent.setup();
  vi.mocked(draftLetter).mockResolvedValueOnce({ ok: false, error: { status: 503, title: "Unavailable" } });
  show({ evidence: ["  پایتون ", "پایتون", "PostgreSQL"] });
  const t = fa.approvals;
  const box = screen.getByDisplayValue("سلام");
  await user.type(box, " و احترام");
  await user.click(screen.getByRole("button", { name: t.rewrite }));
  expect(await screen.findByText(t.rewriteIncomplete)).toBeVisible();
  expect(box).toHaveValue("سلام و احترام");
  const open = screen.getByRole("button", { name: t.fromFacts });
  await user.click(open);
  let dialog = within(await screen.findByRole("dialog"));
  const apply = dialog.getByRole("button", { name: t.factPreview });
  expect(apply).toBeDisabled();
  expect(dialog.getAllByRole("checkbox")).toHaveLength(2);
  await user.click(dialog.getByRole("checkbox", { name: "پایتون" }));
  const greeting = dialog.getByRole("textbox", { name: t.salutation });
  await user.clear(greeting);
  expect(apply).toBeDisabled();
  await user.type(greeting, "سلام همکاران،");
  await user.keyboard("{Escape}");
  expect(box).toHaveValue("سلام و احترام");
  await waitFor(() => expect(open).toHaveFocus());
  await user.keyboard("{Enter}");
  dialog = within(await screen.findByRole("dialog"));
  expect(dialog.getByRole("checkbox", { name: "پایتون" })).toBeChecked();
  await user.click(dialog.getByRole("button", { name: t.factPreview }));
  expect(screen.getByText(t.factSource)).toBeVisible();
  expect(screen.queryByText(t.rewriteIncomplete)).toBeNull();
  const composed = (box as HTMLTextAreaElement).value;
  expect(composed).toMatch(/^سلام همکاران،/);
  expect(composed).toMatch(/پایتون/);
  expect(composed).not.toContain("PostgreSQL");
  await user.click(screen.getByRole("button", { name: t.undo }));
  expect(box).toHaveValue("سلام و احترام");
  expect(screen.getByText(t.editedSource)).toBeVisible();
  expect(draftLetter).toHaveBeenCalledTimes(1);
  expect(decide).not.toHaveBeenCalled();
});

const emptyQuestion = { id: "empty", question: "Years of Python?", answer: "", send: false, by: "person" as const };
const answered = { ...emptyQuestion, answer: "Three years", by: "model" as const, send: true };
const local = { en, fa };

it.each(["en", "fa"] as const)("lets the applicant enter blank questions without suggesting an answer in %s", async (locale) => {
  const user = userEvent.setup();
  const messages = local[locale];
  const t = messages.answers;
  vi.mocked(addQuestions).mockResolvedValueOnce({
    ok: true, data: { model_answered: false, answers: [emptyQuestion] },
  });
  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="UTC">
      <LetterDecision id="card" confirm="review" letter={locale === "fa" ? "سلام" : "Hello"} direct paused={false}
        employer="Studio" kind="application" resume={null} />
    </NextIntlClientProvider>,
  );
  expect(addQuestions).not.toHaveBeenCalled();
  const questions = screen.getByRole("textbox", { name: t.questions });
  await user.type(questions, emptyQuestion.question);
  const manual = screen.getByRole("button", { name: t.addManually });
  manual.focus();
  await user.keyboard("{Enter}");
  const box = await screen.findByRole("textbox", { name: emptyQuestion.question });
  expect(box).toHaveValue("");
  expect(questions).toHaveValue("");
  expect(screen.getByText(t.manual)).toBeVisible();
  expect(screen.queryByText(t.silent)).toBeNull();
  expect(addQuestions).toHaveBeenCalledOnce();
  expect(addQuestions).toHaveBeenCalledWith("card", [emptyQuestion.question]);
  expect(screen.getByRole("checkbox", { name: t.send })).toBeDisabled();
  await user.type(box, "Three years");
  expect(screen.getByRole("checkbox", { name: t.send })).not.toBeChecked();
  expect(askQuestions).not.toHaveBeenCalled();
  expect(decide).not.toHaveBeenCalled();
});

it("keeps manual questions on an older API and never retries through the model", async () => {
  const user = userEvent.setup();
  vi.mocked(addQuestions).mockResolvedValueOnce({ ok: false, error: { status: 404, title: "Missing" } });
  show({ modelEnabled: false });
  const questions = screen.getByRole("textbox", { name: fa.answers.questions });
  await user.type(questions, emptyQuestion.question);
  expect(screen.queryByRole("button", { name: fa.answers.ask })).toBeNull();
  await user.click(screen.getByRole("button", { name: fa.answers.addManually }));
  expect(questions).toHaveValue(emptyQuestion.question);
  expect(addQuestions).toHaveBeenCalledOnce();
  expect(askQuestions).not.toHaveBeenCalled();
  expect(screen.queryByText(fa.answers.manual)).toBeNull();
});

it.each([{ scenario: "missing", rows: [] }, { scenario: "filled", rows: [answered] }])("keeps a manual question when its entry is $scenario", async ({ rows }) => {
  const user = userEvent.setup();
  vi.mocked(addQuestions).mockResolvedValueOnce({ ok: true, data: { model_answered: false, answers: rows } });
  show();
  const questions = screen.getByRole("textbox", { name: fa.answers.questions });
  await user.type(questions, emptyQuestion.question);
  await user.click(screen.getByRole("button", { name: fa.answers.addManually }));
  expect(await screen.findByRole("button", { name: fa.approvals.checkButton })).toHaveFocus();
  expect(questions).toHaveValue(emptyQuestion.question);
  expect(screen.queryByDisplayValue(answered.answer)).toBeNull();
  expect(askQuestions).not.toHaveBeenCalled();
});

it.each(["en", "fa"] as const)("can request one missing answer at the ten-question cap and keeps the choice with the applicant in %s", async (locale) => {
  const user = userEvent.setup();
  const messages = local[locale];
  const remaining = Array.from({ length: 9 }, (_, i) => ({
    id: String(i), question: "Other question " + i, answer: "Kept " + i, send: true, by: "person" as const,
  }));
  vi.mocked(askQuestions).mockResolvedValueOnce({
    ok: true, data: { model_answered: true, answers: [answered, ...remaining] },
  });
  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="UTC">
      <LetterDecision id="card" confirm="review" letter={locale === "fa" ? "سلام" : "Hello"} direct paused={false}
        employer="Studio" kind="application" resume={null} answers={[emptyQuestion, ...remaining]} />
    </NextIntlClientProvider>,
  );
  expect(askQuestions).not.toHaveBeenCalled();
  expect(draftLetter).not.toHaveBeenCalled();
  const retry = screen.getByRole("button", { name: messages.answers.retry + " " + emptyQuestion.question });
  retry.focus();
  await user.keyboard("{Enter}");
  const response = await screen.findByDisplayValue(answered.answer);
  expect(response).toHaveFocus();
  expect(askQuestions).toHaveBeenCalledWith("card", [emptyQuestion.question], locale);
  const checks = screen.getAllByRole("checkbox", { name: messages.answers.send });
  expect(checks[0]).not.toBeChecked();
  expect(checks.slice(1).every((field) => (field as HTMLInputElement).checked)).toBe(true);
  expect(screen.queryByRole("textbox", { name: messages.answers.questions })).toBeNull();
  expect(decide).not.toHaveBeenCalled();
});

it("keeps newer edits, unchecked choices and the unsubmitted question list when an empty row is retried", async () => {
  const user = userEvent.setup();
  let finish: (value: Awaited<ReturnType<typeof askQuestions>>) => void = () => undefined;
  vi.mocked(askQuestions).mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));
  show({ answers: [emptyQuestion] });
  const fresh = screen.getByRole("textbox", { name: fa.answers.questions });
  await user.type(fresh, "Another question?");
  await user.click(screen.getByRole("button", { name: fa.answers.retry + " " + emptyQuestion.question }));
  const editing = screen.getByRole("textbox", { name: emptyQuestion.question });
  await user.type(editing, "My own answer");
  finish({ ok: true, data: { model_answered: true, answers: [answered] } });
  await waitFor(() => expect(screen.getByRole("button", { name: fa.approvals.approveSend })).toBeEnabled());
  expect(editing).toHaveValue("My own answer");
  expect(screen.getByRole("checkbox", { name: fa.answers.send })).not.toBeChecked();
  expect(fresh).toHaveValue("Another question?");
  expect(askQuestions).toHaveBeenCalledTimes(1);
  expect(decide).not.toHaveBeenCalled();
});

it("normalizes repeated questions and counts only new rows toward the limit", async () => {
  const user = userEvent.setup();
  const existing = Array.from({ length: 8 }, (_, i) => ({
    id: String(i), question: "Existing " + i, answer: "Answer", send: false, by: "person" as const,
  }));
  show({ answers: [emptyQuestion, ...existing] });
  const fresh = { id: "new", question: "Languages?", answer: "", send: false, by: "person" as const };
  vi.mocked(askQuestions).mockResolvedValueOnce({
    ok: true, data: { model_answered: true, answers: [answered, ...existing, fresh] },
  });
  await user.type(screen.getByRole("textbox", { name: fa.answers.questions }),
    "Years of   Python?{Enter}Languages?{Enter}Years of Python?");
  await user.click(screen.getByRole("button", { name: fa.answers.ask }));
  expect(await screen.findByDisplayValue(answered.answer)).toBeVisible();
  expect(askQuestions).toHaveBeenCalledWith("card", [emptyQuestion.question, fresh.question], "fa");
  expect(screen.getByRole("textbox", { name: fresh.question })).toHaveValue("");
  expect(decide).not.toHaveBeenCalled();
});

it.each(["draft", "answer", "missing"] as const)("halts a stale review on %s without replacing the person's edits", async (scenario) => {
  const user = userEvent.setup();
  const old = { ...emptyQuestion, answer: "Initial answer" };
  show({ answers: [old], evidence: ["Python"] });
  const letter = screen.getByDisplayValue("سلام");
  await user.type(letter, " دوست عزیز");
  const answer = screen.getByDisplayValue(old.answer);
  await user.type(answer, " kept");
  const conflict = { ok: false as const, error: { status: 409, title: "Conflict" } };
  if (scenario === "draft") {
    vi.mocked(draftLetter).mockResolvedValueOnce(conflict);
    await user.click(screen.getByRole("button", { name: fa.approvals.rewrite }));
  } else {
    vi.mocked(askQuestions).mockResolvedValueOnce(scenario === "answer" ? conflict : {
      ok: true, data: { model_answered: false, answers: [] },
    });
    await user.type(screen.getByRole("textbox", { name: fa.answers.questions }), "Languages?");
    await user.click(screen.getByRole("button", { name: fa.answers.ask }));
  }
  expect(await screen.findByText(fa.approvals.draftChangedBody)).toBeVisible();
  expect(screen.getByRole("button", { name: fa.approvals.checkButton })).toHaveFocus();
  expect(letter).toHaveValue("سلام دوست عزیز");
  expect(letter).toHaveAttribute("readonly");
  expect(answer).toHaveValue("Initial answer kept");
  expect(answer).toHaveAttribute("readonly");
  expect(screen.queryByRole("button", { name: fa.approvals.approveSend })).toBeNull();
  expect(screen.queryByRole("button", { name: fa.approvals.reject })).toBeNull();
  expect(decide).not.toHaveBeenCalled();
});

it("shows no model drafting controls when disabled but keeps the local fact editor", () => {
  show({ modelEnabled: false, evidence: ["Python"], answers: [emptyQuestion] });
  expect(screen.queryByRole("button", { name: fa.approvals.rewrite })).toBeNull();
  expect(screen.queryByRole("button", { name: fa.answers.retry + " " + emptyQuestion.question })).toBeNull();
  expect(screen.getByRole("button", { name: fa.approvals.fromFacts })).toBeEnabled();
  expect(askQuestions).not.toHaveBeenCalled();
  expect(draftLetter).not.toHaveBeenCalled();
});

it("uses only selected evidence, keeps editing local and requires the ordinary confirmation", async () => {
  const user = userEvent.setup();
  const t = en.approvals;
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="UTC">
      <LetterDecision
        id="the-card"
        confirm="review-code"
        letter="My draft"
        employer="Do not copy posting content"
        kind="application"
        direct
        resume={null}
        paused={false}
        evidence={["Python", "Unselected skill", "X".repeat(2_000)]}
      />
    </NextIntlClientProvider>,
  );
  const box = screen.getByDisplayValue("My draft");
  const open = screen.getByRole("button", { name: t.fromFacts });
  await user.click(open);
  const dialog = within(await screen.findByRole("dialog"));
  await user.click(dialog.getByRole("checkbox", { name: "Python" }));
  const tooLong = dialog.getByRole("checkbox", { name: /^X/ });
  await user.click(tooLong);
  const apply = dialog.getByRole("button", { name: t.factPreview });
  expect(apply).toBeDisabled();
  expect(dialog.getByRole("alert")).toHaveTextContent(t.factTooLong);
  await user.click(tooLong);
  const closing = dialog.getByRole("textbox", { name: t.closingLine });
  await user.clear(closing);
  await user.type(closing, "Warm regards");
  const preview = dialog.getByRole("region", { name: t.draftPreview });
  expect(preview).toHaveTextContent("Dear hiring team,");
  expect(preview).toHaveTextContent("Python");
  expect(preview).toHaveTextContent("Warm regards");
  expect(preview).not.toHaveTextContent("Unselected skill");
  expect(preview).not.toHaveTextContent("Do not copy posting content");
  expect(box).toHaveValue("My draft");
  const visibleText = preview.querySelector("p")!.textContent;
  await user.click(apply);
  expect(box).toHaveValue(visibleText);
  await user.click(screen.getByRole("button", { name: t.approveSend }));
  const confirmation = await screen.findByRole("alertdialog");
  expect(confirmation).toHaveTextContent("Warm regards");
  expect(decide).not.toHaveBeenCalled();
  expect(draftLetter).not.toHaveBeenCalled();
});

it("never offers the composer on a follow-up, on an empty package or while stopped", () => {
  show({ kind: "followup", evidence: ["Python"] });
  show({ evidence: ["", " "] });
  expect(screen.queryByRole("button", { name: fa.approvals.fromFacts })).toBeNull();
  show({ paused: true, evidence: ["Python"] });
  expect(screen.getByRole("button", { name: fa.approvals.fromFacts })).toBeDisabled();
});

it("refuses an overlong refinement without silently cutting the proposal, and restores the original source on undo", async () => {
  const user = userEvent.setup();
  show({ facts: ["Python"] });
  const box = screen.getByDisplayValue("سلام");
  await user.click(screen.getByRole("button", { name: "Long suggestion" }));
  expect(box).toHaveValue("سلام");
  expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: fa.approvals.draftTooLong }));
  await user.click(screen.getByRole("button", { name: "letter" }));
  expect(box).toHaveValue("AI edit");
  expect(screen.getByText(fa.approvals.refinedSource)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Undo refine" }));
  expect(box).toHaveValue("سلام");
  expect(screen.queryByText(fa.approvals.refinedSource)).toBeNull();
  expect(screen.queryByRole("button", { name: fa.approvals.undo })).toBeNull();
  expect(decide).not.toHaveBeenCalled();
});

it("keeps changes to a previous answer made during an AI request and leaves suggestions unselected", async () => {
  const user = userEvent.setup();
  const original = { id: "one", question: "Travel?", answer: "Weekends", send: true, by: "person" as const };
  let finish: (value: Awaited<ReturnType<typeof askQuestions>>) => void = () => undefined;
  vi.mocked(askQuestions).mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));
  show({ answers: [original] });
  await user.type(screen.getByRole("textbox", { name: fa.answers.questions }), "Languages?");
  await user.click(screen.getByRole("button", { name: fa.answers.ask }));
  expect(askQuestions).toHaveBeenCalledTimes(1);
  const approve = screen.getByRole("button", { name: fa.approvals.approveSend });
  expect(approve).toBeDisabled();
  expect(screen.getByRole("button", { name: fa.approvals.reject })).toBeDisabled();
  await user.type(screen.getByDisplayValue("Weekends"), " only");
  await user.click(screen.getByRole("checkbox", { name: fa.answers.send }));
  finish({
    ok: true,
    data: {
      model_answered: true,
      answers: [original, { id: "two", question: "Languages?", answer: "Persian", send: true, by: "model" }],
    },
  });
  await screen.findByDisplayValue("Persian");
  expect(screen.getByDisplayValue("Weekends only")).toBeVisible();
  const checks = screen.getAllByRole("checkbox", { name: fa.answers.send });
  expect(checks).toHaveLength(2);
  for (const checkbox of checks) expect(checkbox).not.toBeChecked();
  await waitFor(() => expect(screen.getByRole("button", { name: fa.approvals.approveSend })).toBeEnabled());
  expect(screen.getByRole("button", { name: fa.approvals.reject })).toBeEnabled();
  expect(decide).not.toHaveBeenCalled();
});

it("never truncates an AI answer and requires the applicant to select rewritten wording again", async () => {
  const user = userEvent.setup();
  show({ facts: ["Python"], answers: [{ id: "one", question: "Availability?", answer: "Weekends", send: true, by: "person" }] });
  const input = screen.getByDisplayValue("Weekends");
  const check = screen.getByRole("checkbox", { name: fa.answers.send });
  await user.click(screen.getByRole("button", { name: "Long answer" }));
  expect(input).toHaveValue("Weekends");
  expect(check).toBeChecked();
  expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: fa.answers.invalidSuggestion }));
  await user.click(screen.getByRole("button", { name: "answer" }));
  expect(input).toHaveValue("AI edit");
  expect(check).not.toBeChecked();
  expect(screen.getByText(fa.answers.by.model)).toBeVisible();
  expect(decide).not.toHaveBeenCalled();
});
