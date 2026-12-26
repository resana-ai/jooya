import { expect, it } from "vitest";
import { applicationHistory } from "./application-history";

it("preserves the first search, status and cursor and treats reserved characters as search text", () => {
  const q = "مهندس & QA+ #2";
  const result = applicationHistory({ q: [q, "ignored"], status: "submitted", cursor: "120", redirect: "//elsewhere" });
  expect(result).toMatchObject({ q, status: "submitted", offset: 120 });
  expect(Object.fromEntries(new URLSearchParams(result.suffix))).toEqual({ q, status: "submitted", cursor: "120" });
});

it("drops invalid filters, oversize offsets and foreign destinations", () => {
  expect(applicationHistory({ status: "//elsewhere", cursor: "10001", returnTo: "/settings" }).suffix).toBe("");
  expect(applicationHistory({ q: "x".repeat(250), cursor: "-30" }).suffix).toBe("?q=" + "x".repeat(120));
});
