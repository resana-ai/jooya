import { UIProvider } from "@resana/ui/provider";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { SeveralBar, SeveralGroup, Tick } from "./several";

it.each(["en", "fa"] as const)("counts only %s openings belonging to the visible form", async (locale) => {
  const user = userEvent.setup();
  const action = vi.fn(async () => ({ ok: true as const, data: { changed: [], left: 0 } }));
  const messages = locale === "fa" ? fa : en;
  const t = messages.opportunities;
  function list(ids: string[]) {
    return (
      <SeveralGroup ids={ids}>
        <SeveralBar view="dismissed" action={action} />
        {ids.map((id) => <Tick key={id} id={id} title={id} />)}
      </SeveralGroup>
    );
  }

  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
      <UIProvider locale={locale}>
        <section hidden>{list(["hidden"])}</section>
        <section>{list(["first", "second"])}</section>
      </UIProvider>
    </NextIntlClientProvider>,
  );
  const owner = screen.getByRole("form", { name: t.several }) as HTMLFormElement;
  const controls = within(owner);
  const submit = controls.getByRole("button", { name: t.doIt });
  const all = controls.getByRole("checkbox", { name: t.chooseAll });
  const first = screen.getByRole("checkbox", { name: /first/ });
  expect(submit).toBeDisabled();
  await user.click(first);
  expect(all).toBePartiallyChecked();
  expect(submit).toBeEnabled();
  expect(controls.getByRole("status")).toHaveTextContent(/[1۱]/);
  expect(new FormData(owner).getAll("opening")).toEqual(["first"]);
  all.focus();
  await user.keyboard("[Space]");
  expect(all).toBeChecked();
  expect(new FormData(owner).getAll("opening")).toEqual(["first", "second"]);
  expect(document.querySelector('input[value="hidden"]')).not.toBeChecked();
  await user.click(all);
  expect(submit).toBeDisabled();
  expect(new FormData(owner).getAll("opening")).toEqual([]);
  expect(action).not.toHaveBeenCalled();
});
