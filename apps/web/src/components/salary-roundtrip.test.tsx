import { fireEvent, screen } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { components } from "@/lib/api/schema";
import { formatter } from "@/lib/format";
import { saveCriteria, saveRule, saveSearch, start, tryRule, trySearch } from "@/lib/mutations";
import { MESSAGES, renderUI, translator } from "@/test/intl";
import { CriteriaFields } from "./criteria-fields";
import { RuleEditor } from "./rule-editor";
import { RuleText } from "./rule-text";
import { SearchEditor } from "./search-editor";

const fixture = vi.hoisted(() => ({ call: vi.fn(), locale: "en" as "en" | "fa" }));
vi.mock("@/lib/api/raw", () => ({ call: fixture.call }));
vi.mock("@/lib/api/client", () => ({ isProblem: () => false }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: vi.fn() }));
vi.mock("next-intl/server", () => ({
  getLocale: async () => fixture.locale,
  getTranslations: async (name: string) => translator(name, fixture.locale),
}));
vi.mock("@/i18n/navigation", () => ({ getPathname: vi.fn() }));

const search: components["schemas"]["SearchResponse"] = {
  id: "evening", version: 1, is_main: false, is_active: true, name: "Evening", target_roles: ["Writer"],
  remote_preference: "any", cities: ["Shiraz"], min_match_score: 70, min_salary: 25_000_007, hour: 16, days: [0, 1],
};

function RefreshedSearch() {
  const [saved, setSaved] = useState(search);
  return (
    <>
      <button onClick={() => setSaved({
        ...search, version: 2, name: "Dawn", min_salary: 35_000_002, cities: ["Yazd"], days: [2], hour: 6, daily_limit: 4,
      })}>Refresh</button>
      <SearchEditor search={saved} />
    </>
  );
}

function form(fields: Record<string, string>) {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  return data;
}

describe.each(["en", "fa"] as const)("pay thresholds in %s", (locale) => {
  const f = formatter(locale);
  beforeEach(() => {
    fixture.locale = locale;
    fixture.call.mockReset().mockResolvedValue({ response: { ok: true, status: 200 } });
  });

  it("preserves the exact rial amount when saving a different field in the search", async () => {
    const { container } = renderUI(<SearchEditor search={search} />, locale);
    const editor = container.querySelector("form")!;
    expect(editor.querySelector('[name="min_salary"]')).toHaveValue(f.number(2_500_000.7));
    fireEvent.change(editor.querySelector('[name="name"]')!, { target: { value: "Afternoon" } });
    for (const action of [trySearch, saveSearch]) {
      expect(await action(new FormData(editor))).toMatchObject({ ok: true });
      expect(fixture.call.mock.lastCall![2].body).toMatchObject({ min_salary: 25_000_007, name: "Afternoon" });
    }
  });

  it("uses the refreshed saved version on the next edit instead of reverting the previous save", async () => {
    const { container } = renderUI(<RefreshedSearch />, locale);
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    const editor = container.querySelector("form")!;
    fireEvent.change(editor.querySelector('[name="name"]')!, { target: { value: "Morning" } });
    await saveSearch(new FormData(editor));
    expect(fixture.call.mock.lastCall![2].body).toMatchObject({
      name: "Morning", min_salary: 35_000_002, cities: ["Yazd"], days: [2], hour: 6, daily_limit: 4,
    });
  });

  it("keeps an explicit zero until the person clears the criteria field", async () => {
    const value = { target_roles: ["Writer"], cities: [], remote_preference: "any", min_salary: 0 };
    const { container } = renderUI(<form><CriteriaFields value={value} comma=", " /></form>, locale);
    const editor = container.querySelector("form")!;
    const field = editor.querySelector('[name="min_salary"]')!;
    expect(field).toHaveValue(f.number(0));
    await saveCriteria(new FormData(editor));
    expect(fixture.call.mock.lastCall![2].body.min_salary).toBe(0);
    fireEvent.change(field, { target: { value: "" } });
    await saveCriteria(new FormData(editor));
    expect(fixture.call.mock.lastCall![2].body.min_salary).toBeNull();
  });

  it("keeps a localized saved rule consistent across display, trial and save", async () => {
    const rule = { id: "floor", kind: "pay_below" as const, value: "۲۵۰۰۰۰۰۷" };
    const { container } = renderUI(<><p><RuleText {...rule} /></p><RuleEditor rule={rule} /></>, locale);
    expect(container.querySelector("p")).toHaveTextContent(f.number(2_500_000.7));
    const editor = container.querySelector("form")!;
    expect(editor.querySelector('[name="value"]')).toHaveValue("2500000.7");
    await tryRule(new FormData(editor));
    expect(fixture.call.mock.lastCall![2].body.rule.value).toBe("25000007");
    await saveRule(new FormData(editor));
    expect(fixture.call.mock.lastCall![2].body).toEqual({ value: "25000007" });
  });

  it("uses the same exact conversion on entry and on later edits", async () => {
    for (const [typed, expected] of [["۲٬۵۰۰٬۰۰۰٫۷", 25_000_007], ["٢,٥٠٠,٠٠٠.٧", 25_000_007], ["0.1", 1], ["100,000,000,000,000", 10 ** 15]] as const) {
      for (const action of [start, saveCriteria, saveSearch, trySearch]) {
        await action(form({ min_salary: typed }));
        expect(fixture.call.mock.lastCall![2].body.min_salary).toBe(expected);
      }
    }
    await saveRule(form({ kind: "pay_below", value: "۱۰۰٬۰۰۰٬۰۰۰٬۰۰۰" }));
    expect(fixture.call.mock.lastCall![2].body.value).toBe(String(10 ** 12));
  });

  it("refuses malformed criteria without dropping the salary floor or submitting a trial", async () => {
    for (const min_salary of ["1,23", "۱٫۲۳", "۱۲ هزار", "4e7", "-1", "100000000000000.1"]) {
      for (const action of [start, saveCriteria, saveSearch, trySearch]) {
        expect(await action(form({ min_salary }))).toMatchObject({
          ok: false, error: { status: 422, title: MESSAGES[locale].errors.invalid, fields: { min_salary: expect.any(String) } },
        });
      }
    }
    expect(fixture.call).not.toHaveBeenCalled();
  });

  it("requires a positive pay rule in range for both creating and editing", async () => {
    for (const value of ["", "۰", "۲۰٫۰۲", "2,00", "100000000000.1"]) {
      for (const action of [saveRule, tryRule]) {
        for (const id of ["", "existing"]) {
          expect(await action(form({ id, value, kind: "pay_below" }))).toMatchObject({
            ok: false, error: { status: 422, fields: { value: expect.any(String) } },
          });
        }
      }
    }
    expect(fixture.call).not.toHaveBeenCalled();
  });
});
