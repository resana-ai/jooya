import { act, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import type { ActionResult } from "@/lib/action-result";
import { MESSAGES, renderUI } from "@/test/intl";
import { ActionForm } from "./action-form";
import { Sentence, useSentenceDraft } from "./sentence";

function start(locale: "en" | "fa" = "en") {
  const read = vi.fn<(text: string) => Promise<ActionResult<string>>>();
  const onRead = vi.fn();
  const save = vi.fn(async () => ({ ok: true as const }));

  function Editor() {
    const form = useSentenceDraft();
    return (
      <>
        <Sentence
          key={form.version}
          label="Request"
          hint="One sentence"
          form={form}
          read={read}
          onRead={onRead}
        />
        <ActionForm action={save} onEdit={form.onEdit} onSuccess={form.onSave}>
          <input name="role" aria-label="Role" />
        </ActionForm>
        <button type="button" onClick={form.onSave}>Saved</button>
      </>
    );
  }
  renderUI(<Editor />, locale);
  const t = MESSAGES[locale].sentence;
  const field = screen.getByRole("textbox", { name: "Request" });
  const fill = screen.getByRole("button", { name: t.fill });
  const manual = screen.getByRole("textbox", { name: "Role" });
  const edit = (value: string) => fireEvent.change(field, { target: { value } });
  edit("Developer in Tehran");
  return { t, field, fill, manual, edit, read, save, onRead, user: userEvent.setup() };
}

it.each(["en", "fa"] as const)("protects in-flight manual edits and requires an explicit replacement in %s", async (locale) => {
  const { t, field, fill, manual, read, onRead, user, save } = start(locale);
  let answer!: (result: ActionResult<string>) => void;
  read.mockReturnValueOnce(new Promise<ActionResult<string>>((resolve) => { answer = resolve; }));
  await user.click(fill);
  await user.type(manual, "New role");
  await act(async () => answer({ ok: true, data: "Developer" }));
  expect(await screen.findByText(t.replacePrompt)).toBeVisible();
  expect(onRead).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: t.keep }));
  expect(manual).toHaveValue("New role");
  expect(field).toHaveFocus();
  expect(onRead).not.toHaveBeenCalled();
  read.mockResolvedValueOnce({ ok: true, data: "Engineer" });
  await user.click(fill);
  const use = await screen.findByRole("button", { name: t.replace });
  use.focus();
  await user.keyboard("{Enter}");
  expect(field).toHaveFocus();
  expect(onRead).toHaveBeenCalledExactlyOnceWith("Engineer");
  expect(read).toHaveBeenCalledTimes(2);
  expect(save).not.toHaveBeenCalled();
});

it.each(["retyped", "saved"])("discards a response after a request is %s", async (action) => {
  const { fill, edit, t, read, onRead, user } = start();
  let answer!: (result: ActionResult<string>) => void;
  read.mockReturnValueOnce(new Promise<ActionResult<string>>((resolve) => { answer = resolve; }));
  await user.click(fill);
  if (action === "retyped") edit("Developer in Shiraz");
  else await user.click(screen.getByRole("button", { name: "Saved" }));
  await act(async () => answer({ ok: true, data: "Tehran" }));
  expect(onRead).not.toHaveBeenCalled();
  expect(screen.queryByText(t.filled)).toBeNull();
  expect(screen.queryByRole("button", { name: t.replace })).toBeNull();
});

it("never sends a partial sentence and counts Unicode code points", async () => {
  const { t, read, edit, fill, user, onRead } = start();
  edit("     four    ");
  expect(fill).toBeDisabled();
  edit("🌱".repeat(501));
  expect(fill).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent(t.tooLong);
  expect(read).not.toHaveBeenCalled();
  read.mockResolvedValueOnce({ ok: true, data: "Remote" });
  edit("🌱".repeat(500));
  await user.click(fill);
  expect(await screen.findByText(t.filled)).toBeVisible();
  expect(read).toHaveBeenCalledExactlyOnceWith("🌱".repeat(500));
  expect(onRead).toHaveBeenCalledExactlyOnceWith("Remote");
});

it.each([422, 503, 0])("keeps the original request and retries only on demand (%i)", async (status) => {
  const { read, fill, t, user, field, onRead } = start();
  if (status) read.mockResolvedValueOnce({ ok: false, error: { status, title: "Unavailable" } });
  else read.mockRejectedValueOnce(new TypeError("offline"));
  await user.click(fill);
  expect(await screen.findByText(status === 422 ? t.unclear : t.failed)).toBeVisible();
  expect(field).toHaveValue("Developer in Tehran");
  expect(read).toHaveBeenCalledTimes(1);
  expect(onRead).not.toHaveBeenCalled();
  read.mockResolvedValueOnce({ ok: true, data: "Developer" });
  await user.click(fill);
  expect(await screen.findByText(t.filled)).toBeVisible();
  expect(read).toHaveBeenCalledTimes(2);
});
