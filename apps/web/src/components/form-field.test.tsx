import { fireEvent, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { renderUI } from "@/test/intl";
import { NumberField } from "./form-field";

it("shows a number in the digits of the page and says which numbers are taken", () => {
  renderUI(<NumberField name="cap" label="سقف" min={1} max={10} defaultValue={3} />);
  const field = screen.getByRole<HTMLInputElement>("textbox");
  expect(field.value).toBe("۳");
  for (const good of ["۵", "10", ""]) {
    fireEvent.input(field, { target: { value: good } });
    expect(field.validationMessage).toBe("");
  }
  for (const bad of ["۱۱", "0", "abc", "2.5"]) {
    fireEvent.input(field, { target: { value: bad } });
    expect(field.validationMessage).toBe("عددی از ۱ تا ۱۰ بنویسید.");
  }
});
