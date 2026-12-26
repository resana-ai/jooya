import { UIProvider } from "@resana/ui/provider";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { FilterBar } from "./filter-bar";

const replace = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => "/opportunities",
}));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("status=saved&q=Python&mode=remote&cursor=4"),
}));

afterEach(() => {
  vi.useRealTimers();
  replace.mockReset();
});

function mount(locale: "en" | "fa") {
  const messages = locale === "en" ? en : fa;
  vi.useFakeTimers();
  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="UTC">
      <UIProvider locale={locale}>
        <FilterBar search="Title" selects={[{ name: "mode", label: "Mode", options: [{ value: "remote", label: "Remote" }] }]} />
      </UIProvider>
    </NextIntlClientProvider>,
  );
  return messages.common.clearFilters;
}

it.each(["en", "fa"] as const)("keeps %s filters cleared even while navigation is outstanding", (locale) => {
  const clear = mount(locale);
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Python APIs" } });
  fireEvent.click(screen.getByRole("button", { name: clear }));
  act(() => { vi.advanceTimersByTime(500); });
  expect(replace).toHaveBeenCalledTimes(1);
  expect(replace).toHaveBeenCalledWith("/opportunities?status=saved", { scroll: false });
});

it("combines the pending query with a select change in a single navigation", () => {
  mount("en");
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Data" } });
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "" } });
  act(() => { vi.advanceTimersByTime(500); });
  expect(replace).toHaveBeenCalledTimes(1);
  expect(replace).toHaveBeenCalledWith("/opportunities?status=saved&q=Data", { scroll: false });
});
