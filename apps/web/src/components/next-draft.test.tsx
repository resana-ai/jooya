import { act, fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { ActionForm } from "./action-form";
import { RuleEditor } from "./rule-editor";
import { SearchEditor } from "./search-editor";

const actions = vi.hoisted(() => ({
  saveSearch: vi.fn(), trySearch: vi.fn(), readSearch: vi.fn(),
  saveRule: vi.fn(), tryRule: vi.fn(), readRule: vi.fn(),
}));
vi.mock("@/lib/mutations", () => actions);
vi.mock("@resana/ui/toast", async (load) => ({ ...(await load<object>()), toast: vi.fn() }));

describe.each(["en", "fa"] as const)("saving a new entry in %s", (locale) => {
  const submit = () => act(async () => {
    fireEvent.click(screen.getByRole("button", { name: MESSAGES[locale].common.save }));
  });

  it("sends the second search with its own role and schedule even if edited before the first save returns", async () => {
    const pending = Promise.withResolvers<{ ok: true }>();
    const save = actions.saveSearch.mockReset().mockResolvedValue({ ok: true }).mockReturnValueOnce(pending.promise);
    const { container } = renderUI(<SearchEditor />, locale);
    const roles = () => container.querySelector('[name="target_roles"]')!;
    const hour = () => container.querySelector('[name="hour"]')!;
    fireEvent.change(roles(), { target: { value: "Editor" } });
    await submit();
    expect(save).toHaveBeenCalledOnce();
    expect(Object.fromEntries(save.mock.calls[0]![0])).toMatchObject({ target_roles: "Editor", hour: "8" });
    fireEvent.change(roles(), { target: { value: "طراح" } });
    fireEvent.change(hour(), { target: { value: "0" } });
    await act(async () => pending.resolve({ ok: true }));
    expect(roles()).toHaveValue("طراح");
    expect(hour()).toHaveValue("0");
    await submit();
    expect(save).toHaveBeenCalledTimes(2);
    expect(Object.fromEntries(save.mock.calls[1]![0])).toMatchObject({ target_roles: "طراح", hour: "0" });
    expect(save.mock.calls[1]![0].get("_idem")).not.toBe(save.mock.calls[0]![0].get("_idem"));
    expect(roles()).toHaveValue("");
    expect(hour()).toHaveValue("8");
  });

  it("retains the next rule and sends the newly selected kind rather than resetting it", async () => {
    const pending = Promise.withResolvers<{ ok: true }>();
    const save = actions.saveRule.mockReset().mockResolvedValue({ ok: true }).mockReturnValueOnce(pending.promise);
    const { container } = renderUI(<RuleEditor />, locale);
    const kind = () => container.querySelector('select[name="kind"]')!;
    const field = () => container.querySelector('[name="value"]')!;
    fireEvent.change(field(), { target: { value: "Evening shifts" } });
    await submit();
    expect(save).toHaveBeenCalledOnce();
    expect(Object.fromEntries(save.mock.calls[0]![0])).toMatchObject({ kind: "text_has", value: "Evening shifts" });
    fireEvent.change(kind(), { target: { value: "city" } });
    fireEvent.change(field(), { target: { value: "یزد" } });
    await act(async () => pending.resolve({ ok: true }));
    expect(kind()).toHaveValue("city");
    expect(field()).toHaveValue("یزد");
    await submit();
    expect(save).toHaveBeenCalledTimes(2);
    expect(Object.fromEntries(save.mock.calls[1]![0])).toMatchObject({ kind: "city", value: "یزد" });
    expect(save.mock.calls[1]![0].get("_idem")).not.toBe(save.mock.calls[0]![0].get("_idem"));
    expect(kind()).toHaveValue("text_has");
    expect(field()).toHaveValue("");
  });

  it("still reports every successful response to the original success callback", async () => {
    const pending = Promise.withResolvers<{ ok: true }>();
    const onSuccess = vi.fn();
    renderUI(
      <ActionForm action={() => pending.promise} onSuccess={onSuccess}>
        <input name="note" aria-label="Note" />
        <button type="submit">{MESSAGES[locale].common.save}</button>
      </ActionForm>,
      locale,
    );
    await submit();
    fireEvent.change(screen.getByLabelText("Note"), { target: { value: "Next" } });
    await act(async () => pending.resolve({ ok: true }));
    expect(onSuccess).toHaveBeenCalledExactlyOnceWith({ ok: true });
    expect(screen.getByLabelText("Note")).toHaveValue("Next");
  });
});
