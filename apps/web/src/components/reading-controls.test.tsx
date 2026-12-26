import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ComponentProps } from "react";
import { expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { Brand } from "./brand";
import { Pager, param } from "./pager";
import { Disclosure, Facts, Section } from "./parts";
import { ProductGuide } from "./product-guide";
import { Status } from "./status";
import { ViewTabs } from "./view-tabs";

vi.mock("@/i18n/navigation", () => ({ Link: (props: ComponentProps<"a">) => <a {...props} /> }));
vi.mock("next-intl/server", async () => {
  const { createTranslator } = await import("next-intl");
  const { default: messages } = await import("@/i18n/messages/en.json");
  return {
    getLocale: async () => "en",
    getTranslations: async (namespace: "common" | "meta") => createTranslator({ locale: "en", messages, namespace }),
  };
});

it.each(["fa", "en"] as const)("opens the first %s guide step and lets the next expand independently", (locale) => {
  const { container } = render(<ProductGuide fa={locale === "fa"} />);
  const heading = screen.getByRole("heading", { level: 2 });
  expect(heading).toHaveTextContent(locale === "fa" ? /[آ-ی]/ : /[a-z]/i);
  expect(screen.getByRole("link")).toHaveAttribute("href", "/docs");
  const steps = Array.from(container.querySelectorAll("details"));
  expect(steps.length).toBeGreaterThanOrEqual(3);
  expect(steps.filter((step) => step.open)).toEqual([steps[0]]);
  const summary = steps[1]!.querySelector("summary")!;
  fireEvent.click(summary);
  expect(steps[1]!.open).toBe(true);
  expect(steps[0]!.open).toBe(true);
  fireEvent.click(summary);
  expect(steps[1]!.open).toBe(false);
});

it("keeps the organization separate from the product name and does not reuse a previous selection", async () => {
  const { rerender } = render(await Brand({ org: "North Studio" }));
  expect(screen.getByText(en.meta.name)).toBeVisible();
  expect(screen.getByText("North Studio")).toBeVisible();
  rerender(await Brand({}));
  expect(screen.queryByText("North Studio")).toBeNull();
  expect(screen.getByText(en.meta.name)).toBeVisible();
});

it("keeps the selected view addressable, including an unfamiliar view without a named icon", () => {
  const items = [
    { value: "saved", href: "?view=saved", label: "Personal" },
    { value: "custom-view", href: "?view=custom-view", label: "All" },
  ];
  render(<ViewTabs label="Views" items={items} current="saved" />);
  expect(screen.getByRole("navigation", { name: "Views" })).toBeVisible();
  expect(screen.getByRole("link", { current: "page" })).toHaveAttribute("href", "?view=saved");
  expect(screen.getByRole("link", { name: "All" })).not.toHaveAttribute("aria-current");
});

it("keeps an editable detail hidden until requested and identifies both the label and its value", () => {
  render(<Section title="Summary" description="Only you" actions={<button>Edit</button>}>
    <Disclosure title="Details" description="Current selection">
      <Facts items={[["Name", "North Studio"], ["Count", 0]]} />
    </Disclosure>
  </Section>);
  const opener = screen.getByText("Details");
  expect(opener.closest("details")).not.toHaveAttribute("open");
  fireEvent.click(opener);
  expect(screen.getByRole("button", { name: "Edit" })).toBeVisible();
  expect(screen.getAllByRole("term").map((term) => term.textContent)).toEqual(["Name", "Count"]);
  expect(screen.getAllByRole("definition").map((value) => value.textContent)).toEqual(["North Studio", "0"]);
});

it("labels known and unfamiliar states in a Persian view", () => {
  render(<NextIntlClientProvider locale="fa" messages={fa} timeZone="UTC">
    <Status value="preparing" />
    <Status value="future_status" />
  </NextIntlClientProvider>);
  expect(screen.getByText(fa.status.preparing)).toBeVisible();
  expect(screen.getByText(fa.status.other)).toBeVisible();
});

it("reads the first supplied filter only, treating an empty string as no filter", () => {
  expect(param({ q: ["rain", "sun"] }, "q")).toBe("rain");
  expect(param({ q: "" }, "q")).toBeUndefined();
  expect(param({}, "q")).toBeUndefined();
});

it("follows the server cursor and returns to the first set without dropping repeated filters", async () => {
  const path = "/applications";
  const params = { cursor: ["40", "999"], status: ["saved", "preparing"], q: "A & B", other: undefined };
  const { unmount } = render(await Pager({ path, params, pageSize: 20, next: "60" }));
  const [first, prev, next] = screen.getAllByRole("link");
  const filtered = path + "?status=saved&status=preparing&q=A+%26+B";
  expect(first).toHaveAttribute("href", filtered);
  expect(prev).toHaveAttribute("href", filtered + "&cursor=20");
  expect(prev).toHaveAttribute("rel", "prev");
  expect(next).toHaveAttribute("href", filtered + "&cursor=60");
  expect(next).toHaveAttribute("rel", "next");
  unmount();
  render(await Pager({ path, params: { cursor: "20" }, pageSize: 20 }));
  expect(screen.getByRole("link")).toHaveAttribute("href", path);
  expect(await Pager({ path, params: { cursor: "bad" }, pageSize: 20 })).toBeNull();
});
