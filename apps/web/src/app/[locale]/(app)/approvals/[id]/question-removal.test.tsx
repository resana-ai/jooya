import { toast } from "@resana/ui/toast";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { beforeEach, describe, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { decide, removeQuestion } from "@/lib/mutations";
import { LetterDecision } from "./letter-decision";

vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));
vi.mock("@/lib/mutations", () => ({
  removeQuestion: vi.fn(),
  decide: vi.fn(async () => ({ ok: true })),
}));

beforeEach(() => vi.clearAllMocks());

describe.each(["en", "fa"] as const)("removing a question in %s", (locale) => {
  const messages = locale === "fa" ? fa : en;
  const t = messages.approvals;
  const travel = locale === "fa" ? "امکان سفر دارید؟" : "Can you travel?";
  const shifts = locale === "fa" ? "چه شیفتی؟" : "Which shift?";

  function review() {
    render(
      <NextIntlClientProvider locale={locale} messages={messages} timeZone="UTC">
        <LetterDecision
          id="card"
          confirm="review"
          letter="Hello"
          employer="Studio"
          kind="application"
          direct
          resume={null}
          paused={false}
          modelEnabled={false}
          answers={[
            { id: "travel", question: travel, answer: "Weekly", by: "person", send: true },
            { id: "shift", question: shifts, answer: "Morning", by: "person", send: false },
          ]}
        />
      </NextIntlClientProvider>,
    );
    const answer = screen.getByRole("textbox", { name: travel });
    const row = within(answer.closest("li")!);
    return {
      answer,
      other: screen.getByRole("textbox", { name: shifts }),
      checkbox: row.getByRole("checkbox"),
      remove: row.getByRole("button", { name: messages.answers.remove }),
    };
  }

  it("locks only the disappearing answer and keeps edits and choices on the other row", async () => {
    const user = userEvent.setup();
    const pending = Promise.withResolvers<Awaited<ReturnType<typeof removeQuestion>>>();
    vi.mocked(removeQuestion).mockReturnValueOnce(pending.promise);
    const { answer, other, checkbox, remove } = review();
    await user.click(remove);
    expect(removeQuestion).toHaveBeenCalledWith("card", "travel");
    expect(answer).toHaveAttribute("readonly");
    expect(checkbox).toBeDisabled();
    expect(screen.getByRole("button", { name: t.approveSend })).toBeDisabled();
    await user.type(other, " only");
    await user.click(within(other.closest("li")!).getByRole("checkbox"));
    pending.resolve({ ok: true });
    await waitFor(() => expect(answer).not.toBeInTheDocument());
    expect(other).toHaveValue("Morning only");
    await user.click(screen.getByRole("button", { name: t.approveSend }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Morning only");
    expect(dialog).not.toHaveTextContent("Weekly");
    expect(decide).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: t.approveSend }));
    await waitFor(() => expect(decide).toHaveBeenCalledOnce());
    const form = vi.mocked(decide).mock.calls[0]![0];
    expect(form.get("answers")).toEqual(JSON.stringify({ shift: "Morning only" }));
    expect(removeQuestion).toHaveBeenCalledOnce();
  });

  it.each([404, 409, 504, "interrupted"])("preserves the review and requires a status check after %s", async (status) => {
    const user = userEvent.setup();
    if (typeof status === "number") {
      vi.mocked(removeQuestion).mockResolvedValueOnce({ ok: false, error: { status, title: "Error" } });
    } else {
      vi.mocked(removeQuestion).mockRejectedValueOnce(new Error("Transport interrupted"));
    }
    const { answer, checkbox, remove } = review();
    await user.type(answer, " in spring");
    await user.type(screen.getByDisplayValue("Hello"), " Studio");
    await user.click(remove);
    const check = await screen.findByRole("button", { name: t.checkButton });
    await waitFor(() => expect(check).toHaveFocus());
    expect(answer).toHaveValue("Weekly in spring");
    expect(answer).toHaveAttribute("readonly");
    expect(checkbox).toBeDisabled();
    expect(screen.getByDisplayValue("Hello Studio")).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: t.approveSend })).toBeNull();
    expect(screen.queryByRole("button", { name: t.reject })).toBeNull();
    const message = status === 404 || status === 409 ? t.draftChangedBody : t.removalUnknownBody;
    expect(screen.getByText(message)).toBeVisible();
    expect(screen.queryByText(t.checkBody)).toBeNull();
    expect(removeQuestion).toHaveBeenCalledOnce();
    expect(decide).not.toHaveBeenCalled();
  });

  it("keeps a refused removal editable without an automatic retry", async () => {
    const user = userEvent.setup();
    vi.mocked(removeQuestion).mockResolvedValueOnce({ ok: false, error: { status: 422, title: "Check question" } });
    const { answer, checkbox, remove } = review();
    await user.click(remove);
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: "Check question" })));
    expect(checkbox).toBeChecked();
    await user.type(answer, " only");
    expect(answer).toHaveValue("Weekly only");
    expect(removeQuestion).toHaveBeenCalledOnce();
    expect(decide).not.toHaveBeenCalled();
  });
});
