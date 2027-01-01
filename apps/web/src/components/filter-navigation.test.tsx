import { act, fireEvent, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { FilterBar } from "./filter-bar";

const route = vi.hoisted(() => ({ query: "", replace: vi.fn() }));
vi.mock("@/i18n/navigation", () => ({
  usePathname: () => "/opportunities",
  useRouter: () => ({ replace: route.replace }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(route.query) }));

function Results() {
  const [, refresh] = useState(0);
  return (
    <>
      <FilterBar search="Search" selects={[
        { name: "mode", label: "First", options: [{ value: "remote", label: "remote" }] },
        { name: "fit", label: "Second", options: [{ value: "70", label: "70" }] },
      ]} />
      <button type="button" onClick={() => refresh(n => n + 1)}>Apply navigation</button>
    </>
  );
}

function navigate(query: string) {
  route.query = query;
  fireEvent.click(screen.getByText("Apply navigation"));
}

const type = (value: string) => fireEvent.change(screen.getByRole("searchbox"), { target: { value } });
const tick = () => act(() => { vi.advanceTimersByTime(400); });

beforeEach(() => {
  vi.useFakeTimers();
  route.query = "status=saved&q=Draft&cursor=3";
});
afterEach(() => {
  vi.useRealTimers();
  route.replace.mockReset();
});

describe.each(["en", "fa"] as const)("filter navigation in %s", (locale) => {
  const query = locale === "en" ? "Design" : "طراحی";
  const encoded = encodeURIComponent(query);

  it("takes the new URL as authoritative and cancels the previous unsubmitted search", () => {
    renderUI(<Results />, locale);
    type("Earlier draft");
    navigate("status=saved&q=" + encoded + "&mode=remote");
    tick();
    expect(screen.getByRole("searchbox")).toHaveValue(query);
    expect(route.replace).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Second"), { target: { value: "70" } });
    expect(route.replace).toHaveBeenCalledExactlyOnceWith("/opportunities?status=saved&q=" + encoded + "&mode=remote&fit=70", { scroll: false });
  });

  it("preserves a newer edit while the previous search is loading", () => {
    renderUI(<Results />, locale);
    type("Ready");
    tick();
    expect(route.replace).toHaveBeenCalledExactlyOnceWith("/opportunities?status=saved&q=Ready", { scroll: false });
    type(query);
    navigate("status=saved&q=Ready");
    expect(screen.getByRole("searchbox")).toHaveValue(query);
    tick();
    expect(route.replace).toHaveBeenCalledTimes(2);
    expect(route.replace).toHaveBeenLastCalledWith("/opportunities?status=saved&q=" + encoded, { scroll: false });
  });

  it("combines a pending query with a filter and cancels the timer when clearing", () => {
    route.query += "&mode=remote";
    renderUI(<Results />, locale);
    type(query);
    fireEvent.change(screen.getByLabelText("Second"), { target: { value: "70" } });
    expect(route.replace).toHaveBeenCalledExactlyOnceWith("/opportunities?status=saved&q=" + encoded + "&mode=remote&fit=70", { scroll: false });
    type("More");
    fireEvent.click(screen.getByRole("button", { name: MESSAGES[locale].common.clearFilters }));
    tick();
    expect(route.replace).toHaveBeenCalledTimes(2);
    expect(route.replace).toHaveBeenLastCalledWith("/opportunities?status=saved", { scroll: false });
    expect(screen.getByRole("searchbox")).toHaveValue("");
  });
});

it("retains a second filter selected before the first page response", async () => {
  let finish!: () => void;
  const response = new Promise<void>((resolve) => { finish = resolve; });
  route.replace.mockReturnValueOnce(response);
  renderUI(<Results />, "en");
  fireEvent.change(screen.getByLabelText("First"), { target: { value: "remote" } });
  fireEvent.change(screen.getByLabelText("Second"), { target: { value: "70" } });
  await act(async () => { finish(); });
  expect(route.replace).toHaveBeenLastCalledWith("/opportunities?status=saved&q=Draft&mode=remote&fit=70", { scroll: false });
});
