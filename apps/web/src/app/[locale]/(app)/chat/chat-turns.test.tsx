import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { Conversation } from "./conversation";

const fake = vi.hoisted(() => ({ say: vi.fn(), confirm: vi.fn(), refresh: vi.fn(), toast: vi.fn() }));
vi.mock("@/lib/mutations", () => ({ say: fake.say, confirmProfile: fake.confirm }));
vi.mock("@resana/ui/toast", () => ({ toast: fake.toast }));
vi.mock("@/i18n/navigation", () => ({
  Link: (props: ComponentProps<"a">) => <a {...props} />,
  useRouter: () => ({ refresh: fake.refresh }),
}));

const reply = (words: string, card?: object) => ({
  ok: true, data: { reply_text: words, by_model: true, summary_card: card },
});
const button = (name: string) => screen.getByRole("button", { name });
const chat = MESSAGES.en.chat;
const transport = vi.fn<(url: string, options: RequestInit) => Promise<Response>>();
beforeEach(() => {
  vi.resetAllMocks();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it.each(["fa", "en"] as const)("retrieves a weekly report on request without including its private figures in later chat history (%s)", async (locale) => {
  const t = MESSAGES[locale].chat;
  renderUI(<Conversation onboarded paused voiceEnabled={false} />, locale);
  const user = userEvent.setup();
  const report = locale === "fa" ? "مصاحبه‌ها · ۲" : "Interviews · 2";
  fake.say.mockResolvedValueOnce({
    ok: true, data: { reply_text: report, by_model: false, state: { source: "weekly_report" } },
  });
  const summary = button(t.chips.report);
  const draft = screen.getByRole("textbox", { name: t.message });
  fireEvent.change(draft, { target: { value: "Ask about a role later" } });
  expect(fake.say).not.toHaveBeenCalled();
  summary.focus();
  await user.keyboard("{Enter}");
  expect(await screen.findByText(report)).toBeVisible();
  expect(fake.say).toHaveBeenCalledWith("/report", [], undefined);
  expect(screen.queryByText(t.byModel)).toBeNull();
  expect(draft).toHaveValue("Ask about a role later");
  fake.say.mockResolvedValueOnce(reply("Ask a question"));
  await user.click(button(t.chips.waiting));
  expect(fake.say.mock.calls[1]).toEqual([t.chips.waiting, [], undefined]);
  expect(screen.getByText(report)).toBeVisible();
  expect(draft).toHaveValue("Ask about a role later");
});

it("keeps an unsent draft while using an existing suggestion", async () => {
  renderUI(<Conversation onboarded paused={false} voiceEnabled={false} />, "en");
  const input = screen.getByRole("textbox");
  fireEvent.change(input, { target: { value: "Check my first question later" } });
  fake.say.mockResolvedValueOnce(reply("One role"));
  await userEvent.click(button(chat.chips.best));
  expect(fake.say).toHaveBeenCalledWith(chat.chips.best, [], undefined);
  expect(input).toHaveValue("Check my first question later");
});

it("does not offer the weekly command during onboarding", () => {
  renderUI(<Conversation onboarded={false} paused={false} voiceEnabled={false} />, "en");
  expect(screen.queryByRole("button", { name: chat.chips.report })).toBeNull();
  expect(fake.say).not.toHaveBeenCalled();
});

it("omits a typed report command and receipt while retaining earlier ordinary turns", async () => {
  renderUI(<Conversation onboarded paused={false} voiceEnabled={false} />, "en");
  const user = userEvent.setup();
  const input = screen.getByRole("textbox");
  fake.say.mockResolvedValueOnce(reply("One design role")).mockResolvedValueOnce({
    ok: true,
    data: { reply_text: "Postings reviewed · 12", by_model: false, state: { source: "weekly_report" } },
  }).mockResolvedValueOnce(reply("Choose the best match"));
  await user.click(button(chat.chips.best));
  await user.type(input, "/report");
  await user.click(button(chat.send));
  expect(await screen.findByText("Postings reviewed · 12")).toBeVisible();
  expect(input).toHaveValue("");
  await user.click(button(chat.chips.waiting));
  expect(fake.say.mock.calls[2]).toEqual([chat.chips.waiting, [
    { role: "user", content: chat.chips.best }, { role: "assistant", content: "One design role" },
  ], undefined]);
});

it.each(["fa", "en"] as const)("keeps %s IME input and line breaks until Send, then follows the exact opening", async (locale) => {
  const t = MESSAGES[locale].chat;
  renderUI(<Conversation onboarded paused={false} voiceEnabled={false} />, locale);
  const log = screen.getByRole("log", { name: t.title });
  expect(log).toHaveTextContent(t.hint);
  expect(button(t.send)).toBeDisabled();
  const input = screen.getByRole("textbox", { name: t.message });
  const words = locale === "fa" ? "خبرنگار\nتهران" : "Reporter\nTehran";
  fireEvent.change(input, { target: { value: " " + words + " " } });
  fireEvent.keyDown(input, { key: "Enter", isComposing: true });
  fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
  expect(fake.say).not.toHaveBeenCalled();
  expect(input).toHaveValue(" " + words + " ");
  fake.say.mockResolvedValueOnce(reply("One match", {
    card_type: "hunt_result",
    opportunities: [{ id: "opening_7", title: "Reporter", company_name: "North Desk", match_score: 93 }],
  }));
  fireEvent.keyDown(input, { key: "Enter" });
  expect(await within(log).findByRole("link", { name: "Reporter" })).toHaveAttribute("href", "/opportunities/opening_7");
  expect(within(log).getByText("North Desk")).toBeVisible();
  expect(within(log).getByText(t.byModel)).toBeVisible();
  expect(fake.say).toHaveBeenCalledWith(words, [], undefined);
  expect(input).toHaveValue("");
  fake.say.mockResolvedValueOnce(reply("Ready for review", {
    card_type: "forwarded_opportunity_evaluation",
    actions: [{ opportunity_id: null }, { opportunity_id: "second" }],
  }));
  await userEvent.click(button(t.chips.hunt));
  expect(await within(log).findByRole("link", { name: t.openOpening })).toHaveAttribute("href", "/opportunities/second");
  expect(fake.say.mock.calls[1]).toEqual(["/hunt", [
    { role: "user", content: words }, { role: "assistant", content: "One match" },
  ], undefined]);
  expect(within(log).getByText(t.chips.hunt)).toBeVisible();
  expect(fake.confirm).not.toHaveBeenCalled();
  expect(transport).not.toHaveBeenCalled();
});

it.each(["restart", "confirm"] as const)("summarizes limits before the member chooses %s", async (choice) => {
  const user = userEvent.setup();
  fake.say.mockResolvedValueOnce(reply("Choose carefully", { card_type: "onboarding_summary", sections: [
    { fields: { roles: ["Writer", "Editor"], locations: "Yazd" } },
    { companies: ["Studio A"] }, { autonomy_label: "Review with me", daily_cap: 3 },
  ] })).mockResolvedValueOnce(reply("New questions"));
  fake.confirm.mockResolvedValueOnce(reply("Profile confirmed"));
  renderUI(<Conversation onboarded={false} paused={false} voiceEnabled={false} />, "en");
  expect(screen.getByText(chat.newHint)).toBeVisible();
  expect(fake.say).not.toHaveBeenCalled();
  await user.click(button(chat.chips.begin));
  expect(await screen.findByText("Choose carefully")).toBeVisible();
  expect(screen.getByText(/Writer.*Editor/)).toBeVisible();
  expect(screen.getByText("Studio A")).toBeVisible();
  expect(screen.getByText("Review with me")).toBeVisible();
  expect(screen.getByText(chat.fields.daily_cap).nextElementSibling).toHaveTextContent("3");
  expect(fake.confirm).not.toHaveBeenCalled();
  await user.click(button(chat[choice]));
  if (choice === "confirm") {
    expect(await screen.findByText("Profile confirmed")).toBeVisible();
    expect(fake.confirm).toHaveBeenCalledOnce();
    expect(fake.say).toHaveBeenCalledOnce();
  } else {
    expect(await screen.findByText("New questions")).toBeVisible();
    expect(fake.confirm).not.toHaveBeenCalled();
    expect(fake.say.mock.calls[1]).toEqual([chat.restart, [
      { role: "user", content: chat.chips.begin }, { role: "assistant", content: "Choose carefully" },
    ], true]);
  }
});

it("gives a paused user an explicit resume action and ignores repeat sends while waiting", async () => {
  const result = Promise.withResolvers<unknown>();
  fake.say.mockReturnValue(result.promise);
  renderUI(<Conversation onboarded paused voiceEnabled={false} />, "en");
  expect(screen.queryByRole("button", { name: chat.chips.hunt })).toBeNull();
  await userEvent.click(button(chat.chips.resume));
  expect(screen.getByRole("status")).toHaveTextContent(chat.thinking);
  const input = screen.getByRole("textbox");
  fireEvent.change(input, { target: { value: "Check progress" } });
  fireEvent.keyDown(input, { key: "Enter" });
  expect(fake.say).toHaveBeenCalledOnce();
  expect(fake.say).toHaveBeenCalledWith("/resume", [], undefined);
  await act(async () => result.resolve({ ok: false, error: { title: "Not resumed" } }));
  expect(fake.toast).toHaveBeenCalledWith(expect.objectContaining({ title: "Not resumed", tone: "danger" }));
  expect(input).toHaveValue("Check progress");
  expect(button(chat.send)).toBeEnabled();
});

function microphone() {
  const stop = vi.fn();
  const stream = { getTracks: () => [{ stop }] };
  const permission = vi.fn(async () => stream);
  const began = vi.fn();
  class Recorder {
    stream = stream;
    mimeType = "audio/webm;codecs=opus";
    onstop: (() => void) | null = null;
    ondataavailable: ((event: { data: Blob }) => void) | null = null;
    start = began;
    stop() {
      this.ondataavailable?.({ data: new Blob(["synthetic"]) });
      this.onstop?.();
    }
  }
  const media = new Recorder();
  vi.stubGlobal("MediaRecorder", class { constructor() { return media; } });
  const original = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: permission } });
  const restore = () => {
    if (original) Object.defineProperty(navigator, "mediaDevices", original);
    else Reflect.deleteProperty(navigator, "mediaDevices");
  };
  return { stream, stop, permission, began, media, restore };
}

it("holds keyboard input until an explicit finish and sends exactly one clip in the selected language", async ({ onTestFinished }) => {
  const mic = microphone();
  onTestFinished(mic.restore);
  const fa = MESSAGES.fa.chat;
  const user = userEvent.setup();
  transport.mockResolvedValueOnce(Response.json({ transcript: "سؤال من", reply_text: "پاسخ", by_model: false }));
  fake.say.mockResolvedValue(reply("unexpected"));
  renderUI(<Conversation onboarded paused={false} voiceEnabled />, "fa");
  expect(mic.permission).not.toHaveBeenCalled();
  await user.click(button(fa.record));
  const input = screen.getByRole("textbox");
  fireEvent.change(input, { target: { value: "پیش‌نویس" } });
  fireEvent.keyDown(input, { key: "Enter" });
  expect(fake.say).not.toHaveBeenCalled();
  expect(button(fa.send)).toBeDisabled();
  expect(transport).not.toHaveBeenCalled();
  await user.click(button(fa.stopRecording));
  expect(await screen.findByText("سؤال من")).toBeVisible();
  expect(screen.getByText("پاسخ")).toBeVisible();
  expect(input).toHaveValue("پیش‌نویس");
  expect(mic.stop).toHaveBeenCalledOnce();
  expect(transport).toHaveBeenCalledOnce();
  const [url, options] = transport.mock.calls[0]!;
  expect(url).toBe("/api/voice");
  expect(options.method).toBe("POST");
  const body = options.body as FormData;
  expect(body.get("locale")).toBe("fa");
  expect(body.get("file")).toMatchObject({ name: "voice.webm", type: "audio/webm" });
  expect(fake.refresh).toHaveBeenCalledOnce();
});

it("releases an active microphone on leaving and never sends a late stop event", async ({ onTestFinished }) => {
  const mic = microphone();
  onTestFinished(mic.restore);
  transport.mockResolvedValue(Response.json({}));
  const view = renderUI(<Conversation onboarded paused={false} voiceEnabled />, "en");
  await userEvent.click(button(chat.record));
  expect(button(chat.stopRecording)).toBeVisible();
  view.unmount();
  expect(mic.stop).toHaveBeenCalledOnce();
  mic.media.stop();
  expect(transport).not.toHaveBeenCalled();
});

it("does not start recording if microphone permission arrives after leaving", async ({ onTestFinished }) => {
  const mic = microphone();
  onTestFinished(mic.restore);
  const permission = Promise.withResolvers<typeof mic.stream>();
  mic.permission.mockReturnValueOnce(permission.promise);
  const view = renderUI(<Conversation onboarded paused={false} voiceEnabled />, "en");
  await userEvent.click(button(chat.record));
  view.unmount();
  await act(async () => permission.resolve(mic.stream));
  expect(mic.began).not.toHaveBeenCalled();
  expect(mic.stop).toHaveBeenCalledOnce();
  expect(transport).not.toHaveBeenCalled();
});

it("discards a recording if the device disconnects without Finish", async ({ onTestFinished }) => {
  const mic = microphone();
  onTestFinished(mic.restore);
  renderUI(<Conversation onboarded paused={false} voiceEnabled />, "en");
  await userEvent.click(button(chat.record));
  act(() => { mic.media.stop(); });
  expect(button(chat.record)).toBeEnabled();
  expect(mic.stop).toHaveBeenCalledOnce();
  expect(transport).not.toHaveBeenCalled();
});

it("disables a second permission request, then releases the stream if the recorder fails to start", async ({ onTestFinished }) => {
  const mic = microphone();
  onTestFinished(mic.restore);
  const choice = Promise.withResolvers<typeof mic.stream>();
  mic.permission.mockReturnValueOnce(choice.promise);
  mic.began.mockImplementationOnce(() => { throw new Error("unsupported format"); });
  renderUI(<Conversation onboarded paused={false} voiceEnabled />, "en");
  const record = button(chat.record);
  await userEvent.click(record);
  expect(record).toBeDisabled();
  await userEvent.click(record);
  expect(mic.permission).toHaveBeenCalledOnce();
  await act(async () => choice.resolve(mic.stream));
  expect(mic.stop).toHaveBeenCalledOnce();
  expect(button(chat.record)).toBeEnabled();
  expect(transport).not.toHaveBeenCalled();
});

it("keeps the typed draft and displays the localized error if a finished clip contains no speech", async ({ onTestFinished }) => {
  const mic = microphone();
  onTestFinished(mic.restore);
  transport.mockResolvedValueOnce(Response.json({ code: "no-speech" }, { status: 422 }));
  renderUI(<Conversation onboarded paused={false} voiceEnabled />, "en");
  const input = screen.getByRole("textbox");
  fireEvent.change(input, { target: { value: "Draft" } });
  await userEvent.click(button(chat.record));
  await userEvent.click(button(chat.stopRecording));
  await waitFor(() => expect(fake.toast).toHaveBeenCalledWith({
    title: MESSAGES.en.errors.codes["no-speech"], tone: "danger",
  }));
  expect(transport).toHaveBeenCalledOnce();
  expect(input).toHaveValue("Draft");
  expect(fake.refresh).not.toHaveBeenCalled();
});

it("keeps text usable when microphone permission is denied", async ({ onTestFinished }) => {
  const mic = microphone();
  onTestFinished(mic.restore);
  mic.permission.mockRejectedValueOnce(new Error("permission declined"));
  renderUI(<Conversation onboarded paused={false} voiceEnabled />, "en");
  await userEvent.click(button(chat.record));
  await waitFor(() => expect(fake.toast).toHaveBeenCalledWith(expect.objectContaining({ title: chat.noMicrophone })));
  expect(screen.getByRole("textbox")).toBeEnabled();
  expect(transport).not.toHaveBeenCalled();
});
