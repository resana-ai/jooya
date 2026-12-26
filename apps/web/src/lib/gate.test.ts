import { NextRequest, NextResponse } from "next/server";
import { expect, it, vi } from "vitest";
import proxy from "../proxy";
import { SESSION_COOKIE } from "./constants";

vi.mock("next-intl/middleware", () => ({ default: () => () => NextResponse.next() }));
vi.mock("@/i18n/routing", () => ({ routing: {} }));

const visit = (path: string, cookie = "") =>
  proxy(new NextRequest(`http://localhost:3000${path}`, { headers: cookie ? { cookie } : {} })).headers.get("location");

it("sends a visitor of a personal page to the renewal, which sees the refresh cookie this page never gets", () => {
  const to = new URL(visit("/en/applications?a=1")!);
  expect([to.pathname, to.searchParams.get("returnTo")]).toEqual(["/api/auth/refresh", "/en/applications?a=1"]);
});

it("lets everybody read the public pages and a signed-in person all of them", () => {
  for (const path of ["/", "/en", "/applicationsfoo"]) expect(visit(path)).toBeNull();
  expect(visit("/applications", `${SESSION_COOKIE}=x`)).toBeNull();
});
