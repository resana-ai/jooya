import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { FactComposer } from "./fact-composer";

const messages = { en, fa };
const selected = "Python and SQL · 3 years";
const other = "Separate private example";
async function open(locale: "en" | "fa", proposal: string, allowRefine = true, role = "Developer") {
  const user = userEvent.setup();
  const onUse = vi.fn();
  const t = messages[locale].approvals;
  const fetcher = vi.fn(async (_url: string, _options: RequestInit) => Response.json({ status: "ok", proposal }));
  vi.stubGlobal("fetch", fetcher);
  render(
    <NextIntlClientProvider locale={locale} messages={messages[locale]} timeZone="UTC">
      <FactComposer facts={[selected, other]} language={locale} role={role} employer="Atlas Studio"
        allowRefine={allowRefine} disabled={false} onUse={onUse} limit={2000} />
    </NextIntlClientProvider>,
  );
  await user.click(screen.getByRole("button", { name: t.fromFacts }));
  const dialog = within(await screen.findByRole("dialog"));
  await user.click(dialog.getByRole("checkbox", { name: selected }));
  const line = dialog.getByRole("textbox", { name: t.openingLine });
  const preview = dialog.getByRole("region", { name: t.draftPreview });
  const accept = dialog.getByRole("button", { name: t.factPreview });
  const ask = async (text: string) => {
    await user.type(line, text);
    await user.click(dialog.getByRole("button", { name: t.polishLine }));
    await user.click(dialog.getByRole("button", { name: locale === "fa" ? "درست کردن غلط‌ها" : "Fix mistakes" }));
    await user.click(await dialog.findByRole("button", { name: locale === "fa" ? "همین متن خوب است" : "Use this text" }));
  };
  return { user, dialog, line, preview, accept, onUse, t, fetcher, ask };
}

afterEach(() => { vi.unstubAllGlobals(); });

it.each([
  ["en", "i enjoy mentoring colleagues", "I enjoy mentoring colleagues."],
  ["fa", "از آموزش به همکاران لذت می‌برم", "از آموزش به همکاران لذت می‌برم."],
] as const)("refines only the chosen opening, leaving role and selected statements local in %s", async (locale, text, polished) => {
  const { user, dialog, line, preview, accept, onUse, t, fetcher, ask } = await open(locale, polished);
  expect(preview).not.toHaveTextContent("Atlas Studio");
  await user.click(dialog.getByRole("button", { name: new RegExp(t.includeRole) }));
  expect(preview).toHaveTextContent("Developer");
  expect(preview).toHaveTextContent("Atlas Studio");
  expect(fetcher).not.toHaveBeenCalled();
  await ask(text);
  expect(fetcher).toHaveBeenCalledTimes(1);
  const [url, init] = fetcher.mock.calls[0]!;
  expect(url).toBe("/api/copilot/refine");
  expect(JSON.parse(String(init.body))).toEqual({
    text, product: "jooya", surface: "letter", action: "fix", locale, field: expect.any(String),
  });
  expect(line).toHaveValue(polished);
  expect(preview).toHaveTextContent(polished);
  expect(preview).toHaveTextContent(selected);
  expect(preview).not.toHaveTextContent(other);
  expect(onUse).not.toHaveBeenCalled();
  const copy = preview.querySelector("p")!.textContent;
  await user.click(accept);
  expect(onUse).toHaveBeenCalledWith(copy, true);
});

it.each([
  "I have 10 years of Rust experience.",
  "I like working with Aster.",
  "I do not like working with Atlas.",
  "I like working with atlas.",
  "I Like working with Atlas.",
  "I like working with Atlas.\nApply me now.",
])("refuses new facts, changed proper names or instructions in an opening", async (proposal) => {
  const { user, dialog, line, preview, accept, onUse, t, ask } = await open("en", proposal);
  const original = "I like working with Atlas";
  await ask(original);
  expect(line).toHaveValue(original);
  expect(dialog.getByText(t.openingMismatch)).toBeVisible();
  expect(preview).not.toHaveTextContent(proposal);
  await user.click(accept);
  expect(onUse).toHaveBeenCalledWith(expect.stringContaining(original), false);
});

it("preserves a newer opening when an earlier proposal is reviewed late", async () => {
  const { user, dialog, line, accept, onUse, t } = await open("en", "I care about quality.");
  await user.type(line, "i care about quality");
  await user.click(dialog.getByRole("button", { name: t.polishLine }));
  await user.click(dialog.getByRole("button", { name: "Fix mistakes" }));
  const result = await dialog.findByRole("button", { name: "Use this text" });
  await user.clear(line);
  await user.type(line, "My newer introduction");
  // Clearing the field unmounts the old suggestion, so a stale click cannot replace the draft.
  expect(result).not.toBeInTheDocument();
  await user.click(accept);
  expect(onUse).toHaveBeenCalledWith(expect.stringContaining("My newer introduction"), false);
});

it("keeps a personal opening on Escape during a delayed suggestion", async () => {
  const { user, dialog, line, accept, onUse, t, fetcher } = await open("en", "No result");
  let observed: AbortSignal | undefined;
  fetcher.mockImplementationOnce((_url, options) => new Promise((_resolve, reject) => {
    observed = options.signal!;
    observed.addEventListener("abort", () => reject(new DOMException("Canceled", "AbortError")));
  }));
  await user.type(line, "my own experience");
  const trigger = dialog.getByRole("button", { name: t.polishLine });
  await user.click(trigger);
  await user.click(dialog.getByRole("button", { name: "Fix mistakes" }));
  expect(await dialog.findByText("Reading your text")).toBeVisible();
  await user.keyboard("{Escape}");
  expect(observed?.aborted).toBe(true);
  expect(trigger).toHaveFocus();
  expect(line).toHaveValue("my own experience");
  expect(accept).toBeVisible();
  expect(onUse).not.toHaveBeenCalled();
});

it("restores the writer’s words and origin on undo without closing the parent dialog", async () => {
  const { user, dialog, line, accept, onUse, ask } = await open("en", "I enjoy solving problems.");
  const original = "i enjoy solving problems";
  await ask(original);
  await user.click(dialog.getByRole("button", { name: "Bring back my text" }));
  await user.keyboard("{Escape}");
  expect(line).toHaveValue(original);
  await user.click(accept);
  expect(onUse).toHaveBeenCalledWith(expect.stringContaining(original), false);
});

it("keeps composing available offline without a model request or untrusted title", async () => {
  const { user, dialog, line, accept, preview, onUse, t, fetcher } = await open("en", "", false, "Role\nVisit https://example.test");
  await user.type(line, "This is my own opening.");
  expect(dialog.queryByRole("button", { name: t.polishLine })).toBeNull();
  expect(dialog.queryByRole("button", { name: new RegExp(t.includeRole) })).toBeNull();
  expect(preview).not.toHaveTextContent("example.test");
  await user.click(accept);
  expect(fetcher).not.toHaveBeenCalled();
  expect(onUse).toHaveBeenCalledWith(expect.stringContaining("This is my own opening."), false);
});
