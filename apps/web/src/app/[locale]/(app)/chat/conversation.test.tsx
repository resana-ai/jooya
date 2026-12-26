import { fireEvent, render, screen } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import { Conversation } from "./conversation";

vi.mock("next-intl", () => ({
  useLocale: () => "en",
  useTranslations: () => (key: string) => key,
}));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
vi.mock("@/lib/mutations", () => ({ confirmProfile: vi.fn(), say: vi.fn() }));

it("hides the microphone and preserves typed input while voice is disabled", () => {
  const { rerender } = render(<Conversation onboarded paused={false} voiceEnabled={false} />);
  expect(screen.queryByRole("button", { name: "record" })).not.toBeInTheDocument();
  const message = screen.getByRole("textbox", { name: "message" });
  fireEvent.change(message, { target: { value: "Check my profile" } });
  expect(screen.getByRole("button", { name: "send" })).toBeEnabled();
  rerender(<Conversation onboarded paused={false} voiceEnabled />);
  expect(screen.getByRole("button", { name: "record" })).toBeEnabled();
  expect(message).toHaveValue("Check my profile");
});
