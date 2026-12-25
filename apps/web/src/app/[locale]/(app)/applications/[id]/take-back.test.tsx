import { toast } from "@resana/ui/toast";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { cancelApplication } from "@/lib/mutations";
import { TakeBack } from "./take-back";

vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));
vi.mock("@/lib/mutations", () => ({ cancelApplication: vi.fn() }));
beforeEach(() => { vi.clearAllMocks(); });

function renderCard() {
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <TakeBack id="my-application" job="Software designer" employer="Test workshop" />
    </NextIntlClientProvider>,
  );
}

it("can close the named confirmation without cancelling", async () => {
  const user = userEvent.setup();
  renderCard();
  const trigger = screen.getByRole("button", { name: en.applications.cancel });
  await user.click(trigger);
  const dialog = await screen.findByRole("alertdialog");
  expect(dialog).toHaveTextContent("Software designer");
  expect(dialog).toHaveTextContent("Test workshop");
  const keep = within(dialog).getByRole("button", { name: en.applications.keepApplication });
  await waitFor(() => expect(keep).toHaveFocus());
  await user.click(keep);
  await waitFor(() => expect(trigger).toHaveFocus());
  expect(cancelApplication).not.toHaveBeenCalled();
  await user.keyboard("{Enter}");
  await screen.findByRole("alertdialog");
  await user.keyboard("{Escape}");
  await waitFor(() => expect(trigger).toHaveFocus());
  expect(cancelApplication).not.toHaveBeenCalled();
});

it.each([409, 504, 0])("checks an uncertain cancellation without a second request (%i)", async (status) => {
  const user = userEvent.setup();
  if (status === 0) vi.mocked(cancelApplication).mockRejectedValueOnce(new TypeError("offline"));
  else vi.mocked(cancelApplication).mockResolvedValueOnce({ ok: false, error: { title: "Unavailable", status } });
  renderCard();
  await user.click(screen.getByRole("button", { name: en.applications.cancel }));
  const dialog = await screen.findByRole("alertdialog");
  await user.click(within(dialog).getByRole("button", { name: en.applications.cancel }));
  const read = await screen.findByRole("button", { name: en.applications.readStatus });
  await waitFor(() => expect(read).toHaveFocus());
  expect(toast).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: en.applications.cancel })).toBeNull();
  expect(screen.queryByText(en.applications.cancelled)).toBeNull();
  expect(cancelApplication).toHaveBeenCalledTimes(1);
  expect(vi.mocked(cancelApplication).mock.calls[0]![0].get("id")).toBe("my-application");
});
